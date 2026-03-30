import json
from collections import defaultdict
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Prefetch, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from apps.home.utils import log_action

from .forms import IngredientForm, MenuMensuelForm, MenuTemplateForm, PlatForm, RegimeForm
from .models import (
    AlerteIngredient,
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
    Regime,
    RepasMenu,
)


# ═══════════════════════════════════════════════════════════════
# DASHBOARD
# ═══════════════════════════════════════════════════════════════

@login_required
def dashboard(request):
    today = timezone.localdate()
    context = {
        'page_title': 'Tableau de bord Restauration 2.0',
        'total_ingredients': Ingredient.objects.count(),
        'active_ingredients': Ingredient.objects.filter(est_actif=True).count(),
        'total_plats': Plat.objects.count(),
        'active_plats': Plat.objects.filter(est_actif=True).count(),
        'total_commandes_today': CommandePatient.objects.filter(date_heure_commande__date=today).count(),
        'commandes_en_attente': CommandePatient.objects.filter(date_heure_commande__date=today, statut='Enregistree').count(),
        'commandes_en_cours': CommandePatient.objects.filter(date_heure_commande__date=today, statut='En_Preparation').count(),
        'commandes_servies': CommandePatient.objects.filter(date_heure_commande__date=today, statut='Servie').count(),
        'total_alertes_open': AlerteIngredient.objects.filter(est_resolue=False).count(),
        'total_regimes': Regime.objects.filter(est_actif=True).count(),
        'total_templates': MenuTemplate.objects.count(),
        'recent_commandes': CommandePatient.objects.select_related('repas_menu').order_by('-date_heure_commande')[:8],
        'recent_plats': Plat.objects.order_by('-id')[:8],
    }
    return render(request, 'resto/pages/dashboard.html', context)


# ═══════════════════════════════════════════════════════════════
# INGREDIENTS
# ═══════════════════════════════════════════════════════════════

@login_required
@require_http_methods(['GET', 'POST'])
def ingredients_page(request):
    if request.method == 'POST':
        form = IngredientForm(request.POST)
        if form.is_valid():
            obj = form.save()
            log_action(request.user, obj, 'creation')
            messages.success(request, 'Ingredient cree avec succes.')
            return redirect('resto:ingredients_page')
        messages.error(request, 'Veuillez corriger les erreurs du formulaire ingredient.')
    else:
        form = IngredientForm()

    items = Ingredient.objects.order_by('nom')
    q = request.GET.get('q', '').strip()
    if q:
        items = items.filter(nom__icontains=q)

    return render(
        request,
        'resto/pages/ingredients.html',
        {
            'page_title': 'Ingredients',
            'items': items,
            'form': form,
            'q': q,
        },
    )


@login_required
@require_http_methods(['POST'])
def ingredient_update(request, pk):
    obj = get_object_or_404(Ingredient, pk=pk)
    form = IngredientForm(request.POST, instance=obj)
    if form.is_valid():
        form.save()
        log_action(request.user, obj, 'modification')
        messages.success(request, 'Ingredient mis a jour.')
    else:
        messages.error(request, 'Mise a jour impossible: donnees invalides.')
    return redirect('resto:ingredients_page')


@login_required
@require_http_methods(['POST'])
def ingredient_delete(request, pk):
    obj = get_object_or_404(Ingredient, pk=pk)
    log_action(request.user, obj, 'suppression')
    obj.delete()
    messages.success(request, 'Ingredient supprime.')
    return redirect('resto:ingredients_page')


# ═══════════════════════════════════════════════════════════════
# REGIMES
# ═══════════════════════════════════════════════════════════════

@login_required
@require_http_methods(['GET', 'POST'])
def regimes_page(request):
    if request.method == 'POST':
        form = RegimeForm(request.POST)
        if form.is_valid():
            obj = form.save()
            log_action(request.user, obj, 'creation')
            messages.success(request, 'Regime cree avec succes.')
            return redirect('resto:regimes_page')
        messages.error(request, 'Veuillez corriger les erreurs du formulaire regime.')
    else:
        form = RegimeForm()

    items = (
        Regime.objects.order_by('nom')
        .annotate(nb_plats=Count('plat_regimes'))
        .prefetch_related(
            Prefetch(
                'plat_regimes',
                queryset=PlatRegime.objects.select_related('plat').order_by('plat__nom')[:6],
                to_attr='top_plats',
            )
        )
    )

    return render(
        request,
        'resto/pages/regimes.html',
        {
            'page_title': 'Regimes Dietetiques',
            'items': items,
            'form': form,
        },
    )


@login_required
@require_http_methods(['POST'])
def regime_update(request, pk):
    obj = get_object_or_404(Regime, pk=pk)
    form = RegimeForm(request.POST, instance=obj)
    if form.is_valid():
        form.save()
        log_action(request.user, obj, 'modification')
        messages.success(request, 'Regime mis a jour.')
    else:
        messages.error(request, 'Mise a jour impossible: donnees invalides.')
    return redirect('resto:regimes_page')


@login_required
@require_http_methods(['POST'])
def regime_delete(request, pk):
    obj = get_object_or_404(Regime, pk=pk)
    log_action(request.user, obj, 'suppression')
    obj.delete()
    messages.success(request, 'Regime supprime.')
    return redirect('resto:regimes_page')


# ═══════════════════════════════════════════════════════════════
# PLATS & RECETTES
# ═══════════════════════════════════════════════════════════════

@login_required
@require_http_methods(['GET', 'POST'])
def plats_page(request):
    if request.method == 'POST':
        form = PlatForm(request.POST)
        if form.is_valid():
            plat = form.save()
            # Handle regimes
            PlatRegime.objects.filter(plat=plat).delete()
            for regime in form.cleaned_data['regime_ids']:
                PlatRegime.objects.get_or_create(plat=plat, regime=regime)
            # Handle inline recipe lines
            _save_recipe_lines(request, plat)
            log_action(request.user, plat, 'creation')
            messages.success(request, 'Plat cree avec succes.')
            return redirect('resto:plats_page')
        messages.error(request, 'Veuillez corriger les erreurs du formulaire plat.')
    else:
        form = PlatForm()

    items = (
        Plat.objects.order_by('nom')
        .prefetch_related('plat_regimes__regime', 'lignes_recette__ingredient')
    )
    q = request.GET.get('q', '').strip()
    if q:
        items = items.filter(nom__icontains=q)

    active_ingredients = Ingredient.objects.filter(est_actif=True).order_by('nom')
    ingredients_json = json.dumps([
        {
            'id': ing.pk,
            'nom': ing.nom,
            'unite': ing.unite,
            'prix_unitaire_ht': str(ing.prix_unitaire_ht),
        }
        for ing in active_ingredients
    ])

    return render(
        request,
        'resto/pages/plats.html',
        {
            'page_title': 'Plats & Recettes',
            'items': items,
            'form': form,
            'q': q,
            'ingredients_json': ingredients_json,
        },
    )


def _save_recipe_lines(request, plat):
    """Parse and save inline recipe lines from POST data."""
    ingredient_ids = request.POST.getlist('recipe_ingredient_id')
    quantities = request.POST.getlist('recipe_quantite')
    unites = request.POST.getlist('recipe_unite')

    # Clear existing lines and re-create
    LigneRecette.objects.filter(plat=plat).delete()

    for i in range(len(ingredient_ids)):
        ing_id = ingredient_ids[i].strip()
        qty = quantities[i].strip() if i < len(quantities) else ''
        unite = unites[i].strip() if i < len(unites) else ''
        if ing_id and qty:
            try:
                ingredient = Ingredient.objects.get(pk=int(ing_id))
                LigneRecette.objects.create(
                    plat=plat,
                    ingredient=ingredient,
                    quantite_par_couvert=Decimal(qty),
                    unite=unite or ingredient.unite,
                )
            except (Ingredient.DoesNotExist, Exception):
                pass


@login_required
@require_http_methods(['POST'])
def plat_update(request, pk):
    obj = get_object_or_404(Plat, pk=pk)
    form = PlatForm(request.POST, instance=obj)
    if form.is_valid():
        plat = form.save()
        PlatRegime.objects.filter(plat=plat).delete()
        for regime in form.cleaned_data['regime_ids']:
            PlatRegime.objects.get_or_create(plat=plat, regime=regime)
        _save_recipe_lines(request, plat)
        log_action(request.user, plat, 'modification')
        messages.success(request, 'Plat mis a jour.')
    else:
        messages.error(request, 'Mise a jour impossible: donnees invalides.')
    return redirect('resto:plats_page')


@login_required
@require_http_methods(['POST'])
def plat_delete(request, pk):
    obj = get_object_or_404(Plat, pk=pk)
    log_action(request.user, obj, 'suppression')
    obj.delete()
    messages.success(request, 'Plat supprime.')
    return redirect('resto:plats_page')


# ═══════════════════════════════════════════════════════════════
# MENU TEMPLATES
# ═══════════════════════════════════════════════════════════════

@login_required
@require_http_methods(['GET', 'POST'])
def menu_templates_page(request):
    if request.method == 'POST':
        form = MenuTemplateForm(request.POST)
        if form.is_valid():
            obj = form.save()
            log_action(request.user, obj, 'creation')
            messages.success(request, 'Template menu cree avec succes.')
            return redirect('resto:menu_templates_page')
        messages.error(request, 'Veuillez corriger les erreurs du formulaire template.')
    else:
        form = MenuTemplateForm()

    items = MenuTemplate.objects.annotate(nb_jours=Count('jours')).order_by('-id')
    return render(
        request,
        'resto/pages/menu_templates.html',
        {
            'page_title': 'Menu templates',
            'items': items,
            'form': form,
        },
    )


@login_required
@require_http_methods(['POST'])
def menu_template_update(request, pk):
    obj = get_object_or_404(MenuTemplate, pk=pk)
    form = MenuTemplateForm(request.POST, instance=obj)
    if form.is_valid():
        form.save()
        log_action(request.user, obj, 'modification')
        messages.success(request, 'Template menu mis a jour.')
    else:
        messages.error(request, 'Mise a jour impossible: donnees invalides.')
    return redirect('resto:menu_templates_page')


@login_required
@require_http_methods(['POST'])
def menu_template_delete(request, pk):
    obj = get_object_or_404(MenuTemplate, pk=pk)
    log_action(request.user, obj, 'suppression')
    obj.delete()
    messages.success(request, 'Template menu supprime.')
    return redirect('resto:menu_templates_page')


# ═══════════════════════════════════════════════════════════════
# MENUS MENSUELS
# ═══════════════════════════════════════════════════════════════

@login_required
@require_http_methods(['GET', 'POST'])
def menus_mensuels_page(request):
    if request.method == 'POST':
        form = MenuMensuelForm(request.POST)
        if form.is_valid():
            obj = form.save()
            log_action(request.user, obj, 'creation')
            messages.success(request, 'Menu mensuel cree avec succes.')
            return redirect('resto:menus_mensuels_page')
        messages.error(request, 'Veuillez corriger les erreurs du formulaire menu mensuel.')
    else:
        form = MenuMensuelForm()

    items = MenuMensuel.objects.order_by('-mois')
    return render(
        request,
        'resto/pages/menus_mensuels.html',
        {
            'page_title': 'Menus mensuels',
            'items': items,
            'form': form,
        },
    )


@login_required
@require_http_methods(['POST'])
def menu_mensuel_update(request, pk):
    obj = get_object_or_404(MenuMensuel, pk=pk)
    form = MenuMensuelForm(request.POST, instance=obj)
    if form.is_valid():
        form.save()
        log_action(request.user, obj, 'modification')
        messages.success(request, 'Menu mensuel mis a jour.')
    else:
        messages.error(request, 'Mise a jour impossible: donnees invalides.')
    return redirect('resto:menus_mensuels_page')


@login_required
@require_http_methods(['POST'])
def menu_mensuel_delete(request, pk):
    obj = get_object_or_404(MenuMensuel, pk=pk)
    log_action(request.user, obj, 'suppression')
    obj.delete()
    messages.success(request, 'Menu mensuel supprime.')
    return redirect('resto:menus_mensuels_page')


# ═══════════════════════════════════════════════════════════════
# COMMANDES
# ═══════════════════════════════════════════════════════════════

@login_required
@require_http_methods(['GET'])
def commandes_page(request):
    items = (
        CommandePatient.objects.order_by('-date_heure_commande')
        .prefetch_related(
            'lignes_commande__plat__plat_regimes__regime',
            'lignes_commande__modifications__ingredient',
        )
    )
    return render(
        request,
        'resto/pages/commandes.html',
        {
            'page_title': 'Commandes',
            'items': items,
        },
    )


@login_required
@require_http_methods(['POST'])
def commande_status_update(request, pk):
    obj = get_object_or_404(CommandePatient, pk=pk)
    target = request.POST.get('statut')
    allowed = {'Enregistree': {'En_Preparation'}, 'En_Preparation': {'Servie'}, 'Servie': set()}
    if target in allowed.get(obj.statut, set()):
        obj.statut = target
        obj.save(update_fields=['statut'])
        log_action(request.user, obj, 'modification')
        messages.success(request, 'Statut commande mis a jour.')
    else:
        messages.error(request, 'Transition de statut invalide.')
    return redirect('resto:commandes_page')


# ═══════════════════════════════════════════════════════════════
# PLANS QUOTIDIENS
# ═══════════════════════════════════════════════════════════════

@login_required
@require_http_methods(['GET'])
def plans_page(request):
    items = PlanQuotidien.objects.order_by('-date').prefetch_related('productions__plat', 'besoins_ingredients__ingredient')
    return render(
        request,
        'resto/pages/plans.html',
        {
            'page_title': 'Plans quotidiens',
            'items': items,
        },
    )


@login_required
@require_http_methods(['POST'])
def plan_status_update(request, pk):
    obj = get_object_or_404(PlanQuotidien, pk=pk)
    target = request.POST.get('statut')
    allowed = {'Brouillon': {'Confirme', 'Archive'}, 'Confirme': {'Archive'}, 'Archive': set()}
    if target in allowed.get(obj.statut, set()):
        obj.statut = target
        obj.save(update_fields=['statut'])
        log_action(request.user, obj, 'modification')
        messages.success(request, 'Statut plan mis a jour.')
    else:
        messages.error(request, 'Transition de statut invalide.')
    return redirect('resto:plans_page')


# ═══════════════════════════════════════════════════════════════
# ALERTES
# ═══════════════════════════════════════════════════════════════

@login_required
@require_http_methods(['GET'])
def alertes_page(request):
    items = AlerteIngredient.objects.order_by('-created_at').select_related('ingredient', 'plat', 'menu_mensuel')
    return render(
        request,
        'resto/pages/alertes.html',
        {
            'page_title': 'Alertes',
            'items': items,
        },
    )


@login_required
@require_http_methods(['POST'])
def alerte_resolve_web(request, pk):
    obj = get_object_or_404(AlerteIngredient, pk=pk)
    obj.est_resolue = True
    obj.save(update_fields=['est_resolue'])
    log_action(request.user, obj, 'modification')
    messages.success(request, 'Alerte marquee comme resolue.')
    return redirect('resto:alertes_page')


# ═══════════════════════════════════════════════════════════════
# PASSE CUISINE (KITCHEN)
# ═══════════════════════════════════════════════════════════════

@login_required
@require_http_methods(['GET'])
def kitchen_page(request):
    today = timezone.localdate()
    orders = (
        CommandePatient.objects.filter(date_heure_commande__date=today)
        .order_by('-priorite', 'date_heure_commande')
        .prefetch_related(
            'lignes_commande__plat__plat_regimes__regime',
            'lignes_commande__plat__lignes_recette__ingredient',
            'lignes_commande__modifications__ingredient',
        )
    )

    # KPIs
    all_orders = list(orders)
    count_attente = sum(1 for o in all_orders if o.statut == 'Enregistree')
    count_encours = sum(1 for o in all_orders if o.statut == 'En_Preparation')
    count_done = sum(1 for o in all_orders if o.statut == 'Servie')

    # Aggregate production data
    production_map = {}
    ingredient_needs = defaultdict(lambda: {'ingredient': None, 'total': Decimal('0.000')})

    for order in all_orders:
        for line in order.lignes_commande.all():
            data = production_map.setdefault(
                line.plat_id,
                {'plat': line.plat, 'total': 0, 'done': 0, 'remaining': 0},
            )
            data['total'] += line.quantite
            if order.statut == 'Servie':
                data['done'] += line.quantite
            else:
                data['remaining'] += line.quantite

            # Ingredient needs from recipe
            for recipe in line.plat.lignes_recette.all():
                item = ingredient_needs[recipe.ingredient_id]
                item['ingredient'] = recipe.ingredient
                item['total'] += recipe.quantite_par_couvert * Decimal(str(line.quantite))

    production_list = sorted(production_map.values(), key=lambda x: x['plat'].nom)
    needs_list = sorted(ingredient_needs.values(), key=lambda x: x['ingredient'].nom)

    context = {
        'page_title': 'Passe Cuisine',
        'items': all_orders,
        'today': today,
        'count_total': len(all_orders),
        'count_attente': count_attente,
        'count_encours': count_encours,
        'count_done': count_done,
        'production_list': production_list,
        'needs_list': needs_list,
    }
    return render(request, 'resto/pages/kitchen.html', context)


# ═══════════════════════════════════════════════════════════════
# SEQUENCEUR — MENU PLANNER (3-PANEL)
# ═══════════════════════════════════════════════════════════════

JOURS_SEMAINE = ['Lundi', 'Mardi', 'Mercredi', 'Jeudi', 'Vendredi', 'Samedi', 'Dimanche']
TYPE_REPAS = ['PetitDejeuner', 'Dejeuner', 'Collation', 'Diner']


@login_required
def sequenceur_page(request, pk):
    template = get_object_or_404(MenuTemplate, pk=pk)
    plats = Plat.objects.filter(est_actif=True).prefetch_related('plat_regimes__regime').order_by('nom')

    plats_data = []
    for p in plats:
        regimes = [{'id': pr.regime_id, 'nom': pr.regime.nom} for pr in p.plat_regimes.all()]
        plats_data.append({
            'id': p.pk,
            'nom': p.nom,
            'categorie': p.categorie,
            'est_vip': p.est_vip,
            'regimes': regimes,
        })

    context = {
        'page_title': f'Sequenceur — {template.code}',
        'template': template,
        'plats_json': json.dumps(plats_data),
        'jours': JOURS_SEMAINE,
        'types_repas': TYPE_REPAS,
    }
    return render(request, 'resto/pages/sequenceur.html', context)


@login_required
def api_template_tree(request, pk):
    """Return the full tree of JourMenu → RepasMenu → PositionMenu → OptionPlat for a template."""
    template = get_object_or_404(MenuTemplate, pk=pk)
    jours = (
        template.jours
        .prefetch_related(
            'repas__positions__options__plat__plat_regimes__regime',
        )
        .order_by('jour_semaine')
    )

    # Build ordered tree
    tree = {}
    for jour_name in JOURS_SEMAINE:
        tree[jour_name] = {}
        for repas_type in TYPE_REPAS:
            tree[jour_name][repas_type] = {'jour_menu_id': None, 'repas_menu_id': None, 'positions': []}

    for jour in jours:
        for repas in jour.repas.all():
            node = tree[jour.jour_semaine][repas.type_repas]
            node['jour_menu_id'] = jour.pk
            node['repas_menu_id'] = repas.pk
            positions = []
            for pos in repas.positions.all().order_by('ordre'):
                options = []
                for opt in pos.options.all().order_by('ordre_choix'):
                    regimes = [{'id': pr.regime_id, 'nom': pr.regime.nom} for pr in opt.plat.plat_regimes.all()]
                    options.append({
                        'id': opt.pk,
                        'plat_id': opt.plat_id,
                        'plat_nom': opt.plat.nom,
                        'plat_categorie': opt.plat.categorie,
                        'regimes': regimes,
                        'ordre_choix': opt.ordre_choix,
                    })
                positions.append({
                    'id': pos.pk,
                    'nom_position': pos.nom_position,
                    'ordre': pos.ordre,
                    'groupe_formule': pos.groupe_formule,
                    'est_obligatoire': pos.est_obligatoire,
                    'choix_max': pos.choix_max,
                    'options': options,
                })
            node['positions'] = positions

    return JsonResponse({'template_id': template.pk, 'template_code': template.code, 'tree': tree})


@login_required
@require_http_methods(['POST'])
def api_position_add_plat(request):
    """Add a plat to a position (create OptionPlat)."""
    data = json.loads(request.body)
    template_id = data.get('template_id')
    jour_name = data.get('jour')
    repas_type = data.get('repas')
    position_id = data.get('position_id')
    plat_id = data.get('plat_id')

    template = get_object_or_404(MenuTemplate, pk=template_id)
    plat = get_object_or_404(Plat, pk=plat_id)

    if position_id:
        position = get_object_or_404(PositionMenu, pk=position_id)
    else:
        return JsonResponse({'error': 'position_id is required'}, status=400)

    # Check not already there
    if OptionPlat.objects.filter(position_menu=position, plat=plat).exists():
        return JsonResponse({'error': 'Ce plat est deja dans cette position.'}, status=400)

    max_ordre = OptionPlat.objects.filter(position_menu=position).count()
    opt = OptionPlat.objects.create(
        position_menu=position,
        plat=plat,
        ordre_choix=max_ordre + 1,
    )

    regimes = [{'id': pr.regime_id, 'nom': pr.regime.nom} for pr in plat.plat_regimes.all()]
    return JsonResponse({
        'ok': True,
        'option': {
            'id': opt.pk,
            'plat_id': plat.pk,
            'plat_nom': plat.nom,
            'plat_categorie': plat.categorie,
            'regimes': regimes,
        },
    })


@login_required
@require_http_methods(['POST'])
def api_position_remove_plat(request):
    """Remove a plat from a position (delete OptionPlat)."""
    data = json.loads(request.body)
    option_id = data.get('option_id')
    opt = get_object_or_404(OptionPlat, pk=option_id)
    opt.delete()
    return JsonResponse({'ok': True})


@login_required
@require_http_methods(['POST'])
def api_position_create(request):
    """Create a new PositionMenu for a given day+meal in a template."""
    data = json.loads(request.body)
    template_id = data.get('template_id')
    jour_name = data.get('jour')
    repas_type = data.get('repas')
    nom_position = data.get('nom_position', 'Nouvelle position')
    est_obligatoire = data.get('est_obligatoire', True)
    groupe_formule = data.get('groupe_formule', 'Classique')

    template = get_object_or_404(MenuTemplate, pk=template_id)

    # Get or create JourMenu
    jour, _ = JourMenu.objects.get_or_create(menu_template=template, jour_semaine=jour_name)

    # Get or create RepasMenu
    repas, _ = RepasMenu.objects.get_or_create(jour_menu=jour, type_repas=repas_type)

    # Calculate next order
    max_ordre = PositionMenu.objects.filter(repas_menu=repas).count()

    pos = PositionMenu.objects.create(
        repas_menu=repas,
        nom_position=nom_position,
        ordre=max_ordre + 1,
        groupe_formule=groupe_formule,
        est_obligatoire=est_obligatoire,
        choix_max=1,
    )

    return JsonResponse({
        'ok': True,
        'position': {
            'id': pos.pk,
            'nom_position': pos.nom_position,
            'ordre': pos.ordre,
            'est_obligatoire': pos.est_obligatoire,
            'groupe_formule': pos.groupe_formule,
            'choix_max': pos.choix_max,
            'options': [],
        },
        'jour_menu_id': jour.pk,
        'repas_menu_id': repas.pk,
    })


@login_required
@require_http_methods(['POST'])
def api_position_delete(request, pk):
    """Delete a PositionMenu."""
    pos = get_object_or_404(PositionMenu, pk=pk)
    pos.delete()
    return JsonResponse({'ok': True})


@login_required
def api_ingredients_json(request):
    """Return list of active ingredients as JSON (for recipe builder)."""
    ingredients = Ingredient.objects.filter(est_actif=True).order_by('nom')
    data = [
        {
            'id': ing.pk,
            'nom': ing.nom,
            'unite': ing.unite,
            'prix_unitaire_ht': str(ing.prix_unitaire_ht),
        }
        for ing in ingredients
    ]
    return JsonResponse(data, safe=False)
