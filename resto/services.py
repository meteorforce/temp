import logging
from collections import defaultdict
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from django.db import transaction
from django.db.models import Prefetch, Q
from django.utils import timezone

from .models import (
    AlerteIngredient,
    BesoinIngredient,
    CommandePatient,
    Ingredient,
    JourMenu,
    LigneCommande,
    LigneRecette,
    MenuMensuel,
    MenuTemplate,
    ModificationLigne,
    OptionPlat,
    PlanQuotidien,
    Plat,
    PlatRegime,
    PositionMenu,
    ProductionPlat,
    RepasMenu,
)


logger = logging.getLogger(__name__)


class IngredientService:
    SEUIL_ALERTE_RATIO = Decimal('0.20')

    @transaction.atomic
    def deactivate(self, ingredient: Ingredient):
        logger.debug('IngredientService.deactivate ingredient_id=%s', ingredient.pk)
        if not ingredient.est_actif:
            return {
                'ingredient_id': ingredient.pk,
                'est_actif': False,
                'deactivated_plats': [],
                'future_menu_conflicts': [],
            }

        plat_ids = list(
            LigneRecette.objects.filter(ingredient=ingredient)
            .values_list('plat_id', flat=True)
            .distinct()
        )
        plats = list(Plat.objects.filter(pk__in=plat_ids))

        month_start = timezone.localdate().replace(day=1)
        conflict_items = []

        for plat in plats:
            plat.est_actif = False
            plat.save(update_fields=['est_actif'])
            AlerteIngredient.objects.create(
                ingredient=ingredient,
                plat=plat,
                type_alerte='INGREDIENT_DESACTIVE',
                message=f'Ingredient desactive: plat {plat.nom} desactive automatiquement.',
            )

            menus = (
                MenuMensuel.objects.filter(mois__gte=month_start)
                .filter(
                    Q(template_lundi__jours__repas__positions__options__plat=plat)
                    | Q(template_mardi__jours__repas__positions__options__plat=plat)
                    | Q(template_mercredi__jours__repas__positions__options__plat=plat)
                    | Q(template_jeudi__jours__repas__positions__options__plat=plat)
                    | Q(template_vendredi__jours__repas__positions__options__plat=plat)
                    | Q(template_samedi__jours__repas__positions__options__plat=plat)
                    | Q(template_dimanche__jours__repas__positions__options__plat=plat)
                )
                .distinct()
            )
            for menu in menus:
                AlerteIngredient.objects.create(
                    ingredient=ingredient,
                    plat=plat,
                    menu_mensuel=menu,
                    type_alerte='PLAT_DANS_MENU_FUTUR',
                    message=f'Plat {plat.nom} encore present dans menu mensuel {menu.code}.',
                )
                conflict_items.append(
                    {
                        'plat_id': plat.pk,
                        'plat_nom': plat.nom,
                        'menu_mensuel_id': menu.pk,
                        'menu_mensuel_code': menu.code,
                    }
                )

        ingredient.est_actif = False
        ingredient.save(update_fields=['est_actif'])

        return {
            'ingredient_id': ingredient.pk,
            'est_actif': ingredient.est_actif,
            'deactivated_plats': [{'id': p.pk, 'nom': p.nom} for p in plats],
            'future_menu_conflicts': conflict_items,
        }

    @transaction.atomic
    def reactivate(self, ingredient: Ingredient):
        logger.debug('IngredientService.reactivate ingredient_id=%s', ingredient.pk)
        ingredient.est_actif = True
        ingredient.save(update_fields=['est_actif'])

        AlerteIngredient.objects.filter(
            ingredient=ingredient,
            type_alerte='INGREDIENT_DESACTIVE',
            est_resolue=False,
        ).update(est_resolue=True)

        plats = (
            Plat.objects.filter(lignes_recette__ingredient=ingredient, est_actif=False)
            .distinct()
            .values('id', 'nom')
        )
        return {
            'ingredient_id': ingredient.pk,
            'est_actif': True,
            'still_deactivated_plats': list(plats),
        }

    @transaction.atomic
    def create_stock_alert(self, ingredient: Ingredient, needed_tomorrow: Decimal):
        denominator = Decimal(str(ingredient.stock_actuel)) + Decimal(str(needed_tomorrow))
        if denominator <= 0:
            return None
        ratio = Decimal(str(ingredient.stock_actuel)) / denominator
        if ratio < self.SEUIL_ALERTE_RATIO:
            return AlerteIngredient.objects.create(
                ingredient=ingredient,
                type_alerte='STOCK_CRITIQUE',
                message=(
                    f'Stock critique pour {ingredient.nom}: ratio {ratio:.3f} < '
                    f'{self.SEUIL_ALERTE_RATIO}.'
                ),
            )
        return None


class PlatService:
    @transaction.atomic
    def activate(self, plat: Plat):
        logger.debug('PlatService.activate plat_id=%s', plat.pk)
        lines = list(plat.lignes_recette.select_related('ingredient').all())
        if not lines:
            raise ValueError("Impossible d'activer un plat sans recette.")

        inactive = [ln.ingredient.nom for ln in lines if not ln.ingredient.est_actif]
        if inactive:
            raise ValueError('Ingredients inactifs: ' + ', '.join(inactive))

        plat.est_actif = True
        plat.save(update_fields=['est_actif'])
        return plat

    @transaction.atomic
    def deactivate(self, plat: Plat):
        logger.debug('PlatService.deactivate plat_id=%s', plat.pk)
        plat.est_actif = False
        plat.save(update_fields=['est_actif'])

        month_start = timezone.localdate().replace(day=1)
        menus = (
            MenuMensuel.objects.filter(mois__gte=month_start)
            .filter(
                Q(template_lundi__jours__repas__positions__options__plat=plat)
                | Q(template_mardi__jours__repas__positions__options__plat=plat)
                | Q(template_mercredi__jours__repas__positions__options__plat=plat)
                | Q(template_jeudi__jours__repas__positions__options__plat=plat)
                | Q(template_vendredi__jours__repas__positions__options__plat=plat)
                | Q(template_samedi__jours__repas__positions__options__plat=plat)
                | Q(template_dimanche__jours__repas__positions__options__plat=plat)
            )
            .distinct()
        )

        conflicts = []
        first_line = plat.lignes_recette.select_related('ingredient').first()
        ingredient = first_line.ingredient if first_line else None
        for menu in menus:
            if ingredient is not None:
                AlerteIngredient.objects.create(
                    ingredient=ingredient,
                    plat=plat,
                    menu_mensuel=menu,
                    type_alerte='PLAT_DANS_MENU_FUTUR',
                    message=f'Plat {plat.nom} present dans menu futur {menu.code}.',
                )
            conflicts.append({'id': menu.id, 'code': menu.code})

        return {'plat_id': plat.id, 'future_menu_conflicts': conflicts}

    @transaction.atomic
    def clone(self, plat: Plat, new_name: str):
        clone = Plat.objects.create(
            nom=new_name,
            categorie=plat.categorie,
            est_vip=plat.est_vip,
            prix_extra_ht=plat.prix_extra_ht,
            est_actif=False,
            disponible_en_room_service=plat.disponible_en_room_service,
        )

        for line in plat.lignes_recette.all():
            LigneRecette.objects.create(
                plat=clone,
                ingredient=line.ingredient,
                quantite_par_couvert=line.quantite_par_couvert,
                unite=line.unite,
            )

        for rel in plat.plat_regimes.all():
            PlatRegime.objects.get_or_create(plat=clone, regime=rel.regime)

        return clone


class MenuBuilderService:
    @transaction.atomic
    def clone_template(self, template: MenuTemplate, new_code: str, new_nom: str = ''):
        logger.debug('MenuBuilderService.clone_template template_id=%s', template.pk)
        clone = MenuTemplate.objects.create(code=new_code, nom=new_nom or f'{template.nom} (copie)')

        for jour in template.jours.prefetch_related('repas__positions__options__plat').all():
            cloned_jour = JourMenu.objects.create(
                menu_template=clone,
                jour_semaine=jour.jour_semaine,
            )
            for repas in jour.repas.all():
                cloned_repas = RepasMenu.objects.create(
                    jour_menu=cloned_jour,
                    type_repas=repas.type_repas,
                )
                for pos in repas.positions.all():
                    cloned_pos = PositionMenu.objects.create(
                        repas_menu=cloned_repas,
                        nom_position=pos.nom_position,
                        ordre=pos.ordre,
                        groupe_formule=pos.groupe_formule,
                        est_obligatoire=pos.est_obligatoire,
                        choix_max=pos.choix_max,
                    )
                    for opt in pos.options.all():
                        OptionPlat.objects.create(
                            position_menu=cloned_pos,
                            plat=opt.plat,
                            ordre_choix=opt.ordre_choix,
                        )

        return clone

    def validate_template(self, template: MenuTemplate):
        logger.debug('MenuBuilderService.validate_template template_id=%s', template.pk)
        errors = []
        warnings = []

        jours = template.jours.prefetch_related('repas__positions__options__plat').all()
        for jour in jours:
            for repas in jour.repas.all():
                if not repas.positions.exists():
                    errors.append(f'{jour.jour_semaine}/{repas.type_repas}: aucun position menu.')
                for pos in repas.positions.all():
                    if pos.est_obligatoire and not pos.options.exists():
                        errors.append(
                            f'{jour.jour_semaine}/{repas.type_repas}/{pos.nom_position}: position obligatoire sans option.'
                        )
                    for opt in pos.options.select_related('plat').all():
                        if not opt.plat.est_actif:
                            errors.append(
                                f'{jour.jour_semaine}/{repas.type_repas}/{pos.nom_position}: plat inactif {opt.plat.nom}.'
                            )

        if not jours.exists():
            warnings.append('Le template ne contient aucun jour menu.')

        return {'errors': errors, 'warnings': warnings, 'is_valid': not errors}


class MenuMensuelService:
    day_field_map = {
        0: 'template_lundi',
        1: 'template_mardi',
        2: 'template_mercredi',
        3: 'template_jeudi',
        4: 'template_vendredi',
        5: 'template_samedi',
        6: 'template_dimanche',
    }

    day_name_map = {
        0: 'Lundi',
        1: 'Mardi',
        2: 'Mercredi',
        3: 'Jeudi',
        4: 'Vendredi',
        5: 'Samedi',
        6: 'Dimanche',
    }

    def get_template_for_date(self, target_date):
        logger.debug('MenuMensuelService.get_template_for_date target_date=%s', target_date)
        month_start = target_date.replace(day=1)
        mensuel = MenuMensuel.objects.filter(mois=month_start).first()
        if not mensuel:
            return None
        field_name = self.day_field_map[target_date.weekday()]
        return getattr(mensuel, field_name)

    def resolve_full_tree_for_date(self, target_date):
        template = self.get_template_for_date(target_date)
        if not template:
            return None

        day_name = self.day_name_map[target_date.weekday()]
        jour = (
            template.jours.filter(jour_semaine=day_name)
            .prefetch_related('repas__positions__options__plat__plat_regimes__regime')
            .first()
        )
        if not jour:
            return None

        return {'template': template, 'jour': jour}


class OrderService:
    ORDER_STATUS_TRANSITIONS = {
        'Enregistree': {'En_Preparation'},
        'En_Preparation': {'Servie'},
        'Servie': set(),
    }

    @transaction.atomic
    def place_order(self, payload: dict):
        logger.debug('OrderService.place_order payload=%s', payload)
        now = timezone.now()

        id_sejour = payload['id_sejour']
        type_commande = payload.get('type_commande', 'REPAS_PLANIFIE')
        repas_menu_id = payload.get('repas_menu_id') or payload.get('id_repas_menu')
        service_historique = payload['service_historique']
        type_extra = payload.get('type_extra')
        regime_id = payload.get('regime_id')
        formule = payload.get('formule')

        if type_commande == 'REPAS_PLANIFIE' and not repas_menu_id:
            raise ValueError('id_repas_menu est obligatoire pour une commande planifiee.')
        if type_commande == 'ROOM_SERVICE' and repas_menu_id:
            raise ValueError('id_repas_menu doit etre null pour room service.')

        if type_commande == 'REPAS_PLANIFIE' and type_extra == 'AUTRES':
            raise ValueError("type_extra AUTRES n'est pas valide pour REPAS_PLANIFIE.")
        if type_commande == 'ROOM_SERVICE' and type_extra == 'DOUBLE_REPAS':
            raise ValueError("type_extra DOUBLE_REPAS n'est pas valide pour ROOM_SERVICE.")

        if type_commande == 'REPAS_PLANIFIE' and type_extra != 'DOUBLE_REPAS':
            dup_exists = CommandePatient.objects.filter(
                id_sejour=id_sejour,
                date_heure_commande__date=now.date(),
                type_commande='REPAS_PLANIFIE',
                service_historique=service_historique,
            ).exists()
            if dup_exists:
                raise ValueError('Une commande planifiee existe deja pour ce patient pour ce repas.')

        repas_menu = None
        if repas_menu_id:
            repas_menu = RepasMenu.objects.select_related('jour_menu').get(pk=repas_menu_id)
            allowed_service = {
                'PetitDejeuner': 'PetitDejeuner',
                'Dejeuner': 'Dejeuner',
                'Collation': 'Collation',
                'Diner': 'Diner',
            }
            if allowed_service.get(repas_menu.type_repas) != service_historique:
                raise ValueError('service_historique doit correspondre au type_repas du repas_menu.')

        commande = CommandePatient.objects.create(
            id_sejour=id_sejour,
            type_commande=type_commande,
            repas_menu=repas_menu,
            service_historique=service_historique,
            type_extra=type_extra,
            statut='Enregistree',
            date_heure_commande=now,
        )

        selected_plat_ids = []
        lignes_data = payload.get('lignes_commande', [])

        for line_data in lignes_data:
            plat = Plat.objects.get(pk=line_data['plat_id'])
            quantity = int(line_data.get('quantite', 1))
            if quantity < 1 or quantity > 10:
                raise ValueError('La quantite doit etre comprise entre 1 et 10.')

            forced_supp = type_commande == 'ROOM_SERVICE' or type_extra == 'DOUBLE_REPAS'
            est_supp = forced_supp or bool(line_data.get('est_supplement', False))

            if est_supp and plat.prix_extra_ht <= 0:
                raise ValueError("Ce plat n'a pas de prix supplement configure.")

            prix_extra = plat.prix_extra_ht if est_supp else None

            if type_commande == 'REPAS_PLANIFIE' and repas_menu is not None:
                in_menu = OptionPlat.objects.filter(position_menu__repas_menu=repas_menu, plat=plat).exists()
                if not in_menu and not est_supp:
                    raise ValueError("Le plat n'est pas dans le menu du repas et n'est pas marque supplement.")

            if regime_id:
                compatible = PlatRegime.objects.filter(plat=plat, regime_id=regime_id).exists()
                if not compatible and not est_supp:
                    raise ValueError(f"Le plat '{plat.nom}' n'est pas compatible avec le regime du patient.")

            line = LigneCommande.objects.create(
                commande=commande,
                plat=plat,
                quantite=quantity,
                est_supplement=est_supp,
                prix_extra_applique=prix_extra,
                notes_cuisine=line_data.get('notes_cuisine'),
            )

            selected_plat_ids.append(plat.id)

            for mod_data in line_data.get('modifications', []):
                ingredient = Ingredient.objects.get(pk=mod_data['ingredient_id'])
                action = mod_data['action']
                qty_mod = Decimal(str(mod_data['quantite_modifiee']))
                if qty_mod <= 0:
                    raise ValueError('quantite_modifiee doit etre > 0.')

                if action in ('RETRAIT', 'A_PART'):
                    in_recipe = LigneRecette.objects.filter(plat=plat, ingredient=ingredient).exists()
                    if not in_recipe:
                        raise ValueError("Cet ingredient n'est pas dans la recette de ce plat.")

                impact_prix = Decimal(str(mod_data.get('impact_prix_ht', '0.00')))
                if action == 'A_PART':
                    impact_prix = Decimal('0.00')
                if action == 'RETRAIT' and not est_supp:
                    impact_prix = Decimal('0.00')
                if action == 'AJOUT' and est_supp and impact_prix == Decimal('0.00'):
                    impact_prix = (qty_mod * ingredient.prix_unitaire_ht).quantize(Decimal('0.01'))

                ModificationLigne.objects.create(
                    ligne_commande=line,
                    ingredient=ingredient,
                    action=action,
                    quantite_modifiee=qty_mod,
                    impact_prix_ht=impact_prix,
                )

        if type_commande == 'REPAS_PLANIFIE' and repas_menu is not None:
            self._validate_positions_rules(commande, repas_menu, selected_plat_ids, formule=formule)

        return commande

    def _validate_positions_rules(self, commande, repas_menu, selected_plat_ids, formule=None):
        positions = (
            PositionMenu.objects.filter(repas_menu=repas_menu)
            .prefetch_related('options')
            .order_by('ordre')
        )

        if formule in ('Classique', 'Snack'):
            allowed_groups = {formule, 'Commun'}
            positions = [p for p in positions if p.groupe_formule in allowed_groups]

        for pos in positions:
            option_plat_ids = set(pos.options.values_list('plat_id', flat=True))
            selected_count = sum(1 for pid in selected_plat_ids if pid in option_plat_ids)

            if selected_count > pos.choix_max:
                raise ValueError(
                    f'Vous avez selectionne trop de plats pour la position {pos.nom_position}. '
                    f'Maximum: {pos.choix_max}.'
                )
            if pos.est_obligatoire and selected_count == 0:
                raise ValueError(f"La position obligatoire '{pos.nom_position}' n'a pas ete renseignee.")

    @transaction.atomic
    def add_ligne(self, commande: CommandePatient, payload: dict):
        if commande.statut == 'Servie':
            raise PermissionError('Cette commande a deja ete servie et ne peut plus etre modifiee.')
        return self.place_order(
            {
                'id_sejour': commande.id_sejour,
                'type_commande': commande.type_commande,
                'repas_menu_id': commande.repas_menu_id,
                'service_historique': commande.service_historique,
                'type_extra': commande.type_extra,
                'lignes_commande': [payload],
            }
        )

    @transaction.atomic
    def update_ligne_notes(self, ligne: LigneCommande, notes: str):
        if ligne.commande.statut == 'Servie':
            raise PermissionError('Cette commande a deja ete servie et ne peut plus etre modifiee.')
        ligne.notes_cuisine = notes
        ligne.save(update_fields=['notes_cuisine'])
        return ligne

    @transaction.atomic
    def delete_ligne(self, ligne: LigneCommande):
        if ligne.commande.statut == 'Servie':
            raise PermissionError('Cette commande a deja ete servie et ne peut plus etre modifiee.')
        ligne.delete()

    @transaction.atomic
    def advance_status(self, commande: CommandePatient, target_status: str):
        allowed = self.ORDER_STATUS_TRANSITIONS.get(commande.statut, set())
        if target_status not in allowed:
            raise ValueError('Transition de statut invalide.')
        commande.statut = target_status
        commande.save(update_fields=['statut'])
        return commande


class ProductionService:
    @transaction.atomic
    def generate_plan(self, target_date: date):
        logger.debug('ProductionService.generate_plan target_date=%s', target_date)
        plan = PlanQuotidien.objects.filter(date=target_date).first()
        if plan:
            if plan.statut == 'Confirme':
                raise ValueError('Un plan confirme existe deja pour cette date. Passez-le en Brouillon pour le regenerer.')
            if plan.statut == 'Archive':
                raise PermissionError('Ce plan est archive et ne peut pas etre regenere.')
            plan.productions.all().delete()
            plan.besoins_ingredients.all().delete()
        else:
            month_start = target_date.replace(day=1)
            plan = PlanQuotidien.objects.create(
                date=target_date,
                menu_mensuel=MenuMensuel.objects.filter(mois=month_start).first(),
                statut='Brouillon',
            )

        orders = (
            CommandePatient.objects.filter(
                date_heure_commande__date=target_date,
                statut__in=['Enregistree', 'En_Preparation', 'Servie'],
            )
            .prefetch_related(
                'lignes_commande',
                'lignes_commande__modifications__ingredient',
                'lignes_commande__plat__lignes_recette__ingredient',
            )
        )

        production_map = {}
        for order in orders:
            for line in order.lignes_commande.all():
                data = production_map.setdefault(
                    line.plat_id,
                    {'plat': line.plat, 'count': 0, 'exceptions': []},
                )
                data['count'] += line.quantite

                mods = list(line.modifications.all())
                if mods or line.notes_cuisine:
                    chunks = [f'Chambre {order.id_sejour}:']
                    retraits = [m.ingredient.nom for m in mods if m.action == 'RETRAIT']
                    ajouts = [m.ingredient.nom for m in mods if m.action == 'AJOUT']
                    a_parts = [m.ingredient.nom for m in mods if m.action == 'A_PART']
                    if retraits:
                        chunks.append('SANS ' + ', '.join(retraits) + '.')
                    if ajouts:
                        chunks.append('EXTRA ' + ', '.join(ajouts) + '.')
                    if a_parts:
                        chunks.append('A PART ' + ', '.join(a_parts) + '.')
                    if line.notes_cuisine:
                        chunks.append('Note: ' + line.notes_cuisine)
                    data['exceptions'].append(' '.join(chunks))

        for data in production_map.values():
            ProductionPlat.objects.create(
                plan_quotidien=plan,
                plat=data['plat'],
                quantite_a_produire=data['count'],
                notes_agregees='\n'.join(data['exceptions']) if data['exceptions'] else None,
            )

        needs_map = defaultdict(lambda: {'ingredient': None, 'total': Decimal('0.000')})
        for order in orders:
            for line in order.lignes_commande.all():
                ordered_qty = Decimal(str(line.quantite))
                for recipe in line.plat.lignes_recette.all():
                    item = needs_map[recipe.ingredient_id]
                    item['ingredient'] = recipe.ingredient
                    item['total'] += recipe.quantite_par_couvert * ordered_qty

                for mod in line.modifications.all():
                    item = needs_map[mod.ingredient_id]
                    item['ingredient'] = mod.ingredient
                    if mod.action == 'AJOUT':
                        item['total'] += mod.quantite_modifiee * ordered_qty
                    elif mod.action == 'RETRAIT':
                        item['total'] -= mod.quantite_modifiee * ordered_qty

        for ingredient_id, data in needs_map.items():
            if data['total'] < 0:
                logger.warning(
                    'Besoin calcule negatif pour ingredient_id=%s date=%s, clamp a 0.',
                    ingredient_id,
                    target_date,
                )
                data['total'] = Decimal('0.000')

            if data['total'] <= 0:
                continue

            qty = data['total'].quantize(Decimal('0.001'), rounding=ROUND_HALF_UP)
            cost = (qty * data['ingredient'].prix_unitaire_ht).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

            BesoinIngredient.objects.create(
                plan_quotidien=plan,
                ingredient=data['ingredient'],
                quantite_totale=qty,
                cout_estime_ht=cost,
            )

            if data['ingredient'].stock_actuel < qty:
                AlerteIngredient.objects.create(
                    ingredient=data['ingredient'],
                    type_alerte='STOCK_CRITIQUE',
                    message=(
                        f'Stock insuffisant pour {data["ingredient"].nom}: '
                        f'besoin {qty} {data["ingredient"].unite}, '
                        f'disponible {data["ingredient"].stock_actuel} {data["ingredient"].unite}.'
                    ),
                )

        plan.statut = 'Confirme'
        plan.save(update_fields=['statut'])
        return plan

    @transaction.atomic
    def update_production_line(self, plan: PlanQuotidien, plat_id: int, payload: dict):
        prod = ProductionPlat.objects.get(plan_quotidien=plan, plat_id=plat_id)
        if 'quantite_a_produire' in payload:
            prod.quantite_a_produire = int(payload['quantite_a_produire'])
        if 'notes_agregees' in payload:
            prod.notes_agregees = payload['notes_agregees']
        prod.save()
        return prod


class BillingService:
    TVA = Decimal('0.20')

    def get_supplement_total_for_sejour(self, sejour_id: int):
        lines = (
            LigneCommande.objects.filter(commande__id_sejour=sejour_id, est_supplement=True)
            .select_related('commande', 'plat')
            .order_by('commande__date_heure_commande')
        )

        total_ht = Decimal('0.00')
        rows = []
        for line in lines:
            price = line.prix_extra_applique or Decimal('0.00')
            line_total = (price * Decimal(str(line.quantite))).quantize(Decimal('0.01'))
            total_ht += line_total
            rows.append(
                {
                    'plat_nom': line.plat.nom,
                    'quantite': line.quantite,
                    'prix_extra_applique': str(price),
                    'date': line.commande.date_heure_commande.isoformat(),
                    'type_extra': line.commande.type_extra,
                }
            )

        total_ht = total_ht.quantize(Decimal('0.01'))
        total_ttc = (total_ht * (Decimal('1.00') + self.TVA)).quantize(Decimal('0.01'))
        return {'total_ht': str(total_ht), 'total_ttc': str(total_ttc), 'lines': rows}
