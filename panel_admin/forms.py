import re

from django import forms
from django.utils.safestring import mark_safe

from core.models import Category, Employee, Expense, Product


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ['name', 'image', 'emoji']
        widgets = {'image': forms.ClearableFileInput(attrs={'accept': 'image/*'})}


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = ['category', 'name', 'cost_price', 'price', 'image', 'emoji', 'is_active']
        widgets = {'image': forms.ClearableFileInput(attrs={'accept': 'image/*'})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['cost_price'].required = False
        self.fields['cost_price'].help_text = "Faqat admin ko'radi, sotuvchi oynasida chiqmaydi. Bo'sh qoldirsangiz 0 bo'ladi."
        self.fields['price'].help_text = "Sotuvchi oynasida va chekda shu narx ko'rinadi."

    def clean_cost_price(self):
        return self.cleaned_data.get('cost_price') or 0


def _local_digits(value):
    """Raqamlardan +998 ni olib tashlab, oxirgi 9 ta raqamni qaytaradi."""
    d = re.sub(r'\D', '', value or '')
    if d.startswith('998') and len(d) > 9:
        d = d[3:]
    return d


def _fmt_local(d):
    return ' '.join(x for x in (d[:2], d[2:5], d[5:7], d[7:9]) if x)


class PhoneWidget(forms.TextInput):
    """+998 qo'zg'almas prefiks, foydalanuvchi faqat 9 ta raqam yozadi."""

    def format_value(self, value):
        return _fmt_local(_local_digits(value)[:9]) if value else ''

    def render(self, name, value, attrs=None, renderer=None):
        attrs = dict(attrs or {}, placeholder='90 123 45 67', maxlength='12', inputmode='numeric',
                     autocomplete='off', style='border:0;outline:0;flex:1;padding:8px 8px 8px 0;font:inherit;background:transparent',
                     oninput="var d=this.value.replace(/\D/g,'').slice(0,9);"
                             "this.value=[d.slice(0,2),d.slice(2,5),d.slice(5,7),d.slice(7,9)].filter(Boolean).join(' ')")
        inner = super().render(name, value, attrs, renderer)
        return mark_safe(
            '<span style="display:inline-flex;align-items:center;border:1px solid #ccc;border-radius:6px;background:#fff">'
            '<span style="padding:8px 4px 8px 10px;font-weight:600;color:#333;user-select:none">+998</span>'
            + inner + '</span>')


class UserForm(forms.ModelForm):
    password = forms.CharField(label='Parol', min_length=4, widget=forms.PasswordInput(render_value=False), required=False,
                               help_text="Kamida 4 ta belgi. Tahrirlashda bo'sh qoldirsangiz, eski parol o'zgarmaydi.")

    class Meta:
        model = Employee
        fields = ['first_name', 'last_name', 'phone', 'role']
        widgets = {'phone': PhoneWidget()}

    def clean_phone(self):
        local = _local_digits(self.cleaned_data['phone'])
        if len(local) != 9:
            raise forms.ValidationError("Telefon raqamini to'liq kiriting (9 ta raqam). Masalan: 90 123 45 67")
        for e in Employee.objects.exclude(pk=self.instance.pk):
            if _local_digits(e.phone) == local:
                raise forms.ValidationError('Bu raqam allaqachon boshqa foydalanuvchida bor.')
        return '+998 ' + _fmt_local(local)

    def clean_password(self):
        pw = self.cleaned_data['password']
        if not self.instance.pk and not pw:
            raise forms.ValidationError('Parolni kiriting.')
        return pw

    def save(self, commit=True):
        emp = super().save(commit=False)
        if self.cleaned_data['password']:
            emp.set_password(self.cleaned_data['password'])
        if commit:
            emp.save()
        return emp


class ExpenseForm(forms.ModelForm):
    class Meta:
        model = Expense
        fields = ['name', 'amount', 'date', 'note']
        widgets = {'date': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d')}
