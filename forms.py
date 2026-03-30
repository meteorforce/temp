from django import forms

from .models import Ingredient, MenuMensuel, MenuTemplate, Plat, Regime


class IngredientForm(forms.ModelForm):
    class Meta:
        model = Ingredient
        fields = ['nom', 'unite', 'prix_unitaire_ht', 'stock_actuel', 'est_actif']
        widgets = {
            'nom': forms.TextInput(attrs={'class': 'form-control'}),
            'unite': forms.Select(attrs={'class': 'form-select'}),
            'prix_unitaire_ht': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.0001'}),
            'stock_actuel': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.001'}),
            'est_actif': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


class RegimeForm(forms.ModelForm):
    class Meta:
        model = Regime
        fields = ['nom', 'est_actif']
        widgets = {
            'nom': forms.TextInput(attrs={'class': 'form-control'}),
            'est_actif': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


class PlatForm(forms.ModelForm):
    regime_ids = forms.ModelMultipleChoiceField(
        queryset=Regime.objects.filter(est_actif=True).order_by('nom'),
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )

    class Meta:
        model = Plat
        fields = [
            'nom',
            'categorie',
            'est_vip',
            'prix_extra_ht',
            'est_actif',
            'disponible_en_room_service',
        ]
        widgets = {
            'nom': forms.TextInput(attrs={'class': 'form-control'}),
            'categorie': forms.Select(attrs={'class': 'form-select'}),
            'est_vip': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'prix_extra_ht': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}),
            'est_actif': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'disponible_en_room_service': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


class MenuTemplateForm(forms.ModelForm):
    class Meta:
        model = MenuTemplate
        fields = ['code', 'nom']
        widgets = {
            'code': forms.TextInput(attrs={'class': 'form-control'}),
            'nom': forms.TextInput(attrs={'class': 'form-control'}),
        }


class MenuMensuelForm(forms.ModelForm):
    class Meta:
        model = MenuMensuel
        fields = [
            'code',
            'mois',
            'template_lundi',
            'template_mardi',
            'template_mercredi',
            'template_jeudi',
            'template_vendredi',
            'template_samedi',
            'template_dimanche',
        ]
        widgets = {
            'code': forms.TextInput(attrs={'class': 'form-control'}),
            'mois': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'template_lundi': forms.Select(attrs={'class': 'form-select'}),
            'template_mardi': forms.Select(attrs={'class': 'form-select'}),
            'template_mercredi': forms.Select(attrs={'class': 'form-select'}),
            'template_jeudi': forms.Select(attrs={'class': 'form-select'}),
            'template_vendredi': forms.Select(attrs={'class': 'form-select'}),
            'template_samedi': forms.Select(attrs={'class': 'form-select'}),
            'template_dimanche': forms.Select(attrs={'class': 'form-select'}),
        }
