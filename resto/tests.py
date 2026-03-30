from datetime import date, timedelta
from decimal import Decimal

from django.test import TestCase

from .models import (
    CommandePatient,
    Ingredient,
    LigneRecette,
    JourMenu,
    MenuMensuel,
    MenuTemplate,
    OptionPlat,
    Plat,
    PositionMenu,
    RepasMenu,
)
from .services import IngredientService, MenuMensuelService, OrderService, ProductionService


class RestoCoreRulesTests(TestCase):
    def setUp(self):
        self.ingredient = Ingredient.objects.create(
            nom='Riz',
            unite='KG',
            prix_unitaire_ht=Decimal('10.0000'),
            stock_actuel=Decimal('5.000'),
        )
        self.plat = Plat.objects.create(
            nom='Riz Blanc',
            categorie='Garniture',
            prix_extra_ht=Decimal('20.00'),
            est_actif=False,
        )
        LigneRecette.objects.create(
            plat=self.plat,
            ingredient=self.ingredient,
            quantite_par_couvert=Decimal('0.2000'),
            unite='KG',
        )
        self.repas_menu = self._build_repas_menu('Dejeuner')

    def _build_repas_menu(self, type_repas):
        template = MenuTemplate.objects.create(code=f'TMPL-{type_repas}')
        jour = JourMenu.objects.create(menu_template=template, jour_semaine='Lundi')
        repas_menu = RepasMenu.objects.create(jour_menu=jour, type_repas=type_repas)
        position = PositionMenu.objects.create(
            repas_menu=repas_menu,
            nom_position='Plat principal',
            ordre=1,
            groupe_formule='Classique',
            est_obligatoire=True,
            choix_max=1,
        )
        OptionPlat.objects.create(position_menu=position, plat=self.plat, ordre_choix=1)
        return repas_menu

    def test_duplicate_ingredient_name_case_insensitive(self):
        with self.assertRaises(Exception):
            Ingredient.objects.create(
                nom='riz',
                unite='KG',
                prix_unitaire_ht=Decimal('12.0000'),
                stock_actuel=Decimal('1.000'),
            )

    def test_deactivate_ingredient_deactivates_related_plats(self):
        IngredientService().deactivate(self.ingredient)
        self.plat.refresh_from_db()
        self.assertFalse(self.plat.est_actif)

    def test_resolve_menu_without_month_returns_none(self):
        svc = MenuMensuelService()
        self.assertIsNone(svc.get_template_for_date(date.today()))

    def test_unique_planned_order_same_service_same_day(self):
        payload = {
            'id_sejour': 100,
            'type_commande': 'REPAS_PLANIFIE',
            'id_repas_menu': self.repas_menu.id,
            'service_historique': 'Dejeuner',
            'lignes_commande': [
                {'plat_id': self.plat.id, 'quantite': 1}
            ],
        }
        OrderService().place_order(payload)
        with self.assertRaises(ValueError):
            OrderService().place_order(payload)

    def test_double_repas_allows_second_order(self):
        payload_std = {
            'id_sejour': 101,
            'type_commande': 'REPAS_PLANIFIE',
            'id_repas_menu': self.repas_menu.id,
            'service_historique': 'Dejeuner',
            'lignes_commande': [
                {'plat_id': self.plat.id, 'quantite': 1}
            ],
        }
        OrderService().place_order(payload_std)

        payload_double = {
            'id_sejour': 101,
            'type_commande': 'REPAS_PLANIFIE',
            'id_repas_menu': self.repas_menu.id,
            'type_extra': 'DOUBLE_REPAS',
            'service_historique': 'Dejeuner',
            'lignes_commande': [
                {'plat_id': self.plat.id, 'quantite': 1}
            ],
        }
        cmd = OrderService().place_order(payload_double)
        self.assertTrue(all(line.est_supplement for line in cmd.lignes_commande.all()))

    def test_generate_plan_confirmed_then_conflict(self):
        payload = {
            'id_sejour': 200,
            'type_commande': 'ROOM_SERVICE',
            'service_historique': 'Hors_Service',
            'type_extra': 'AUTRES',
            'lignes_commande': [
                {'plat_id': self.plat.id, 'quantite': 2}
            ],
        }
        OrderService().place_order(payload)

        target_date = date.today()
        plan = ProductionService().generate_plan(target_date)
        self.assertEqual(plan.statut, 'Confirme')

        with self.assertRaises(ValueError):
            ProductionService().generate_plan(target_date)

    def test_statut_backward_transition_blocked(self):
        payload = {
            'id_sejour': 300,
            'type_commande': 'ROOM_SERVICE',
            'service_historique': 'Hors_Service',
            'type_extra': 'AUTRES',
            'lignes_commande': [
                {'plat_id': self.plat.id, 'quantite': 1}
            ],
        }
        cmd = OrderService().place_order(payload)
        svc = OrderService()
        svc.advance_status(cmd, 'En_Preparation')
        svc.advance_status(cmd, 'Servie')
        with self.assertRaises(ValueError):
            svc.advance_status(cmd, 'En_Preparation')
