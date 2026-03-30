from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone


class Ingredient(models.Model):
    UNITE_CHOICES = [
        ('KG', 'KG'),
        ('L', 'L'),
        ('PCS', 'PCS'),
        ('U', 'U'),
    ]

    nom = models.CharField(max_length=150)
    unite = models.CharField(max_length=3, choices=UNITE_CHOICES)
    prix_unitaire_ht = models.DecimalField(max_digits=10, decimal_places=4)
    stock_actuel = models.DecimalField(max_digits=10, decimal_places=3, default=Decimal('0.000'))
    est_actif = models.BooleanField(default=True)

    class Meta:
        db_table = 'resto_ingredient'
        constraints = [
            models.UniqueConstraint(
                models.functions.Lower('nom'),
                name='resto_ingredient_nom_ci_uniq',
            ),
            models.CheckConstraint(
                check=Q(prix_unitaire_ht__gt=0),
                name='resto_ingredient_prix_gt_0',
            ),
            models.CheckConstraint(
                check=Q(stock_actuel__gte=0),
                name='resto_ingredient_stock_gte_0',
            ),
        ]

    def clean(self):
        dup = Ingredient.objects.filter(nom__iexact=self.nom).exclude(pk=self.pk)
        if dup.exists():
            raise ValidationError({'nom': 'Un ingredient avec ce nom existe deja.'})
        if self.prix_unitaire_ht <= 0:
            raise ValidationError({'prix_unitaire_ht': 'Le prix unitaire doit etre superieur a zero.'})
        if self.stock_actuel < 0:
            raise ValidationError({'stock_actuel': 'Le stock actuel ne peut pas etre negatif.'})

    def __str__(self):
        return self.nom


class Plat(models.Model):
    CATEGORIE_CHOICES = [
        ('Entree', 'Entree'),
        ('G.Piece', 'G.Piece'),
        ('Garniture', 'Garniture'),
        ('Dessert', 'Dessert'),
        ('Snack', 'Snack'),
        ('Boisson', 'Boisson'),
    ]

    nom = models.CharField(max_length=150)
    categorie = models.CharField(max_length=20, choices=CATEGORIE_CHOICES)
    est_vip = models.BooleanField(default=False)
    prix_extra_ht = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    est_actif = models.BooleanField(default=True)
    disponible_en_room_service = models.BooleanField(default=False)

    class Meta:
        db_table = 'resto_plat'
        constraints = [
            models.UniqueConstraint(
                models.functions.Lower('nom'),
                name='resto_plat_nom_ci_uniq',
            ),
            models.CheckConstraint(
                check=Q(prix_extra_ht__gte=0),
                name='resto_plat_prix_extra_gte_0',
            ),
        ]

    @property
    def prix_couvert_ht(self):
        total = Decimal('0.0000')
        for ligne in self.lignes_recette.select_related('ingredient').all():
            total += ligne.quantite_par_couvert * ligne.ingredient.prix_unitaire_ht
        return total

    def __str__(self):
        return self.nom


class LigneRecette(models.Model):
    UNITE_CHOICES = Ingredient.UNITE_CHOICES

    plat = models.ForeignKey(Plat, on_delete=models.CASCADE, related_name='lignes_recette')
    ingredient = models.ForeignKey(Ingredient, on_delete=models.PROTECT, related_name='lignes_recette')
    quantite_par_couvert = models.DecimalField(max_digits=8, decimal_places=4)
    unite = models.CharField(max_length=3, choices=UNITE_CHOICES)

    class Meta:
        db_table = 'resto_ligne_recette'
        constraints = [
            models.UniqueConstraint(fields=['plat', 'ingredient'], name='resto_ligne_recette_unique'),
            models.CheckConstraint(
                check=Q(quantite_par_couvert__gt=0),
                name='resto_ligne_recette_qty_gt_0',
            ),
        ]

    def clean(self):
        if self.unite != self.ingredient.unite:
            raise ValidationError({'unite': "L'unite de la ligne recette doit correspondre a l'unite de l'ingredient."})

    def __str__(self):
        return f'{self.plat.nom} - {self.ingredient.nom}'


class Regime(models.Model):
    nom = models.CharField(max_length=100)
    est_actif = models.BooleanField(default=True)

    class Meta:
        db_table = 'resto_regime'
        constraints = [
            models.UniqueConstraint(
                models.functions.Lower('nom'),
                name='resto_regime_nom_ci_uniq',
            )
        ]

    def __str__(self):
        return self.nom


class PlatRegime(models.Model):
    plat = models.ForeignKey(Plat, on_delete=models.CASCADE, related_name='plat_regimes')
    regime = models.ForeignKey(Regime, on_delete=models.CASCADE, related_name='plat_regimes')

    class Meta:
        db_table = 'resto_plat_regime'
        constraints = [
            models.UniqueConstraint(fields=['plat', 'regime'], name='resto_plat_regime_uniq')
        ]


class MenuTemplate(models.Model):
    TYPE_CYCLE_CHOICES = [('Hebdomadaire', 'Hebdomadaire')]

    code = models.CharField(max_length=50, unique=True)
    nom = models.CharField(max_length=100, blank=True)
    type_cycle = models.CharField(max_length=20, choices=TYPE_CYCLE_CHOICES, default='Hebdomadaire')

    class Meta:
        db_table = 'resto_menu_template'

    def __str__(self):
        return self.code


class MenuMensuel(models.Model):
    code = models.CharField(max_length=50, unique=True)
    mois = models.DateField(unique=True)

    template_lundi = models.ForeignKey(MenuTemplate, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    template_mardi = models.ForeignKey(MenuTemplate, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    template_mercredi = models.ForeignKey(MenuTemplate, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    template_jeudi = models.ForeignKey(MenuTemplate, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    template_vendredi = models.ForeignKey(MenuTemplate, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    template_samedi = models.ForeignKey(MenuTemplate, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    template_dimanche = models.ForeignKey(MenuTemplate, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')

    class Meta:
        db_table = 'resto_menu_mensuel'

    def save(self, *args, **kwargs):
        if self.mois:
            self.mois = self.mois.replace(day=1)
        super().save(*args, **kwargs)


class JourMenu(models.Model):
    JOUR_CHOICES = [
        ('Lundi', 'Lundi'),
        ('Mardi', 'Mardi'),
        ('Mercredi', 'Mercredi'),
        ('Jeudi', 'Jeudi'),
        ('Vendredi', 'Vendredi'),
        ('Samedi', 'Samedi'),
        ('Dimanche', 'Dimanche'),
    ]

    menu_template = models.ForeignKey(MenuTemplate, on_delete=models.CASCADE, related_name='jours')
    jour_semaine = models.CharField(max_length=10, choices=JOUR_CHOICES)

    class Meta:
        db_table = 'resto_jour_menu'
        constraints = [
            models.UniqueConstraint(fields=['menu_template', 'jour_semaine'], name='resto_jour_menu_uniq')
        ]


class RepasMenu(models.Model):
    TYPE_REPAS_CHOICES = [
        ('PetitDejeuner', 'PetitDejeuner'),
        ('Dejeuner', 'Dejeuner'),
        ('Collation', 'Collation'),
        ('Diner', 'Diner'),
    ]

    jour_menu = models.ForeignKey(JourMenu, on_delete=models.CASCADE, related_name='repas')
    type_repas = models.CharField(max_length=20, choices=TYPE_REPAS_CHOICES)

    class Meta:
        db_table = 'resto_repas_menu'
        constraints = [
            models.UniqueConstraint(fields=['jour_menu', 'type_repas'], name='resto_repas_menu_uniq')
        ]


class PositionMenu(models.Model):
    GROUPE_FORMULE_CHOICES = [
        ('Classique', 'Classique'),
        ('Snack', 'Snack'),
        ('Commun', 'Commun'),
    ]

    repas_menu = models.ForeignKey(RepasMenu, on_delete=models.CASCADE, related_name='positions')
    nom_position = models.CharField(max_length=80)
    ordre = models.IntegerField()
    groupe_formule = models.CharField(max_length=20, choices=GROUPE_FORMULE_CHOICES, default='Classique')
    est_obligatoire = models.BooleanField(default=True)
    choix_max = models.IntegerField(default=1)

    class Meta:
        db_table = 'resto_position_menu'
        constraints = [
            models.UniqueConstraint(fields=['repas_menu', 'ordre'], name='resto_position_menu_uniq')
        ]


class OptionPlat(models.Model):
    position_menu = models.ForeignKey(PositionMenu, on_delete=models.CASCADE, related_name='options')
    plat = models.ForeignKey(Plat, on_delete=models.CASCADE, related_name='option_positions')
    ordre_choix = models.IntegerField()

    class Meta:
        db_table = 'resto_option_plat'
        constraints = [
            models.UniqueConstraint(fields=['position_menu', 'plat'], name='resto_option_plat_uniq')
        ]


class CommandePatient(models.Model):
    TYPE_COMMANDE_CHOICES = [
        ('REPAS_PLANIFIE', 'REPAS_PLANIFIE'),
        ('ROOM_SERVICE', 'ROOM_SERVICE'),
    ]
    SERVICE_CHOICES = [
        ('PetitDejeuner', 'PetitDejeuner'),
        ('Dejeuner', 'Dejeuner'),
        ('Collation', 'Collation'),
        ('Diner', 'Diner'),
        ('Hors_Service', 'Hors_Service'),
    ]
    TYPE_EXTRA_CHOICES = [
        ('DOUBLE_REPAS', 'DOUBLE_REPAS'),
        ('AUTRES', 'AUTRES'),
    ]
    STATUT_CHOICES = [
        ('Enregistree', 'Enregistree'),
        ('En_Preparation', 'En_Preparation'),
        ('Servie', 'Servie'),
    ]
    PRIORITE_CHOICES = [
        ('NORMAL', 'NORMAL'),
        ('URGENT', 'URGENT'),
    ]

    id_sejour = models.BigIntegerField()
    date_heure_commande = models.DateTimeField(default=timezone.now)
    type_commande = models.CharField(max_length=20, choices=TYPE_COMMANDE_CHOICES, default='REPAS_PLANIFIE')
    repas_menu = models.ForeignKey(RepasMenu, on_delete=models.SET_NULL, null=True, blank=True, related_name='commandes')
    service_historique = models.CharField(max_length=20, choices=SERVICE_CHOICES)
    type_extra = models.CharField(max_length=20, choices=TYPE_EXTRA_CHOICES, null=True, blank=True)
    statut = models.CharField(max_length=20, choices=STATUT_CHOICES, default='Enregistree')
    priorite = models.CharField(max_length=10, choices=PRIORITE_CHOICES, default='NORMAL')

    class Meta:
        db_table = 'resto_commande_patient'


class LigneCommande(models.Model):
    commande = models.ForeignKey(CommandePatient, on_delete=models.CASCADE, related_name='lignes_commande')
    plat = models.ForeignKey(Plat, on_delete=models.PROTECT, related_name='lignes_commande')
    quantite = models.IntegerField(default=1)
    est_supplement = models.BooleanField(default=False)
    prix_extra_applique = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    notes_cuisine = models.CharField(max_length=255, null=True, blank=True)

    class Meta:
        db_table = 'resto_ligne_commande'
        constraints = [
            models.CheckConstraint(check=Q(quantite__gte=1), name='resto_ligne_commande_qty_gte_1')
        ]


class ModificationLigne(models.Model):
    ACTION_CHOICES = [
        ('AJOUT', 'AJOUT'),
        ('RETRAIT', 'RETRAIT'),
        ('A_PART', 'A_PART'),
    ]

    ligne_commande = models.ForeignKey(LigneCommande, on_delete=models.CASCADE, related_name='modifications')
    ingredient = models.ForeignKey(Ingredient, on_delete=models.PROTECT, related_name='modifications')
    action = models.CharField(max_length=10, choices=ACTION_CHOICES)
    quantite_modifiee = models.DecimalField(max_digits=8, decimal_places=4)
    impact_prix_ht = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))

    class Meta:
        db_table = 'resto_modification_ligne'
        constraints = [
            models.UniqueConstraint(
                fields=['ligne_commande', 'ingredient', 'action'],
                name='resto_modification_ligne_uniq',
            ),
            models.CheckConstraint(
                check=Q(quantite_modifiee__gt=0),
                name='resto_modification_ligne_qty_gt_0',
            ),
        ]


class PlanQuotidien(models.Model):
    STATUT_CHOICES = [
        ('Brouillon', 'Brouillon'),
        ('Confirme', 'Confirme'),
        ('Archive', 'Archive'),
    ]

    date = models.DateField(unique=True)
    menu_mensuel = models.ForeignKey(MenuMensuel, on_delete=models.SET_NULL, null=True, blank=True, related_name='plans')
    statut = models.CharField(max_length=10, choices=STATUT_CHOICES, default='Brouillon')

    class Meta:
        db_table = 'resto_plan_quotidien'


class ProductionPlat(models.Model):
    plan_quotidien = models.ForeignKey(PlanQuotidien, on_delete=models.CASCADE, related_name='productions')
    plat = models.ForeignKey(Plat, on_delete=models.PROTECT, related_name='productions')
    quantite_a_produire = models.IntegerField()
    notes_agregees = models.TextField(null=True, blank=True)

    class Meta:
        db_table = 'resto_production_plat'


class BesoinIngredient(models.Model):
    plan_quotidien = models.ForeignKey(PlanQuotidien, on_delete=models.CASCADE, related_name='besoins_ingredients')
    ingredient = models.ForeignKey(Ingredient, on_delete=models.PROTECT, related_name='besoins_ingredients')
    quantite_totale = models.DecimalField(max_digits=12, decimal_places=3)
    cout_estime_ht = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        db_table = 'resto_besoin_ingredient'


class AlerteIngredient(models.Model):
    TYPE_CHOICES = [
        ('INGREDIENT_DESACTIVE', 'INGREDIENT_DESACTIVE'),
        ('PLAT_DANS_MENU_FUTUR', 'PLAT_DANS_MENU_FUTUR'),
        ('STOCK_CRITIQUE', 'STOCK_CRITIQUE'),
    ]

    ingredient = models.ForeignKey(Ingredient, on_delete=models.CASCADE, related_name='alertes')
    plat = models.ForeignKey(Plat, on_delete=models.SET_NULL, null=True, blank=True, related_name='alertes')
    menu_mensuel = models.ForeignKey(MenuMensuel, on_delete=models.SET_NULL, null=True, blank=True, related_name='alertes')
    type_alerte = models.CharField(max_length=30, choices=TYPE_CHOICES)
    message = models.TextField()
    est_resolue = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = 'resto_alerte_ingredient'
