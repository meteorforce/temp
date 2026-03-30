from django.contrib import admin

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
    Regime,
    RepasMenu,
)


admin.site.register(Ingredient)
admin.site.register(Plat)
admin.site.register(LigneRecette)
admin.site.register(Regime)
admin.site.register(PlatRegime)
admin.site.register(MenuTemplate)
admin.site.register(MenuMensuel)
admin.site.register(JourMenu)
admin.site.register(RepasMenu)
admin.site.register(PositionMenu)
admin.site.register(OptionPlat)
admin.site.register(CommandePatient)
admin.site.register(LigneCommande)
admin.site.register(ModificationLigne)
admin.site.register(PlanQuotidien)
admin.site.register(ProductionPlat)
admin.site.register(BesoinIngredient)
admin.site.register(AlerteIngredient)
