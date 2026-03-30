from django.urls import path

from . import views_web

app_name = 'resto'

urlpatterns = [
    path('', views_web.dashboard, name='dashboard'),

    path('ingredients/', views_web.ingredients_page, name='ingredients_page'),
    path('ingredients/<int:pk>/update/', views_web.ingredient_update, name='ingredient_update'),
    path('ingredients/<int:pk>/delete/', views_web.ingredient_delete, name='ingredient_delete'),

    path('plats/', views_web.plats_page, name='plats_page'),
    path('plats/<int:pk>/update/', views_web.plat_update, name='plat_update'),
    path('plats/<int:pk>/delete/', views_web.plat_delete, name='plat_delete'),

    path('regimes/', views_web.regimes_page, name='regimes_page'),
    path('regimes/<int:pk>/update/', views_web.regime_update, name='regime_update'),
    path('regimes/<int:pk>/delete/', views_web.regime_delete, name='regime_delete'),

    path('menu-templates/', views_web.menu_templates_page, name='menu_templates_page'),
    path('menu-templates/<int:pk>/update/', views_web.menu_template_update, name='menu_template_update'),
    path('menu-templates/<int:pk>/delete/', views_web.menu_template_delete, name='menu_template_delete'),

    path('menus-mensuels/', views_web.menus_mensuels_page, name='menus_mensuels_page'),
    path('menus-mensuels/<int:pk>/update/', views_web.menu_mensuel_update, name='menu_mensuel_update'),
    path('menus-mensuels/<int:pk>/delete/', views_web.menu_mensuel_delete, name='menu_mensuel_delete'),

    path('commandes/', views_web.commandes_page, name='commandes_page'),
    path('commandes/<int:pk>/status/', views_web.commande_status_update, name='commande_status_update'),

    path('kitchen/', views_web.kitchen_page, name='kitchen_page'),

    path('plans-quotidiens/', views_web.plans_page, name='plans_page'),
    path('plans-quotidiens/<int:pk>/status/', views_web.plan_status_update, name='plan_status_update'),

    path('alertes/', views_web.alertes_page, name='alertes_page'),
    path('alertes/<int:pk>/resolve/', views_web.alerte_resolve_web, name='alerte_resolve_web'),

    # Sequenceur
    path('sequenceur/<int:pk>/', views_web.sequenceur_page, name='sequenceur_page'),

    # JSON APIs for Sequenceur
    path('api/template/<int:pk>/tree/', views_web.api_template_tree, name='api_template_tree'),
    path('api/position/add-plat/', views_web.api_position_add_plat, name='api_position_add_plat'),
    path('api/position/remove-plat/', views_web.api_position_remove_plat, name='api_position_remove_plat'),
    path('api/position/create/', views_web.api_position_create, name='api_position_create'),
    path('api/position/<int:pk>/delete/', views_web.api_position_delete, name='api_position_delete'),

    # JSON APIs for Recipe Builder
    path('api/ingredients/', views_web.api_ingredients_json, name='api_ingredients_json'),
]
