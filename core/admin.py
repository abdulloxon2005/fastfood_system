from django import forms
from django.contrib import admin

from .models import Category, Employee, Expense, Order, OrderItem, PasswordChange, Product, Setting


class EmployeeAdminForm(forms.ModelForm):
    password = forms.CharField(
        label='Parol', min_length=4, required=False, widget=forms.PasswordInput(render_value=False),
        help_text="Kamida 4 ta belgi. Tahrirlashda bo'sh qoldirsangiz, eski parol o'zgarmaydi.")

    class Meta:
        model = Employee
        fields = ['first_name', 'last_name', 'phone', 'role', 'is_frozen']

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


admin.site.site_header = 'Aka-Uka Kafe — Super admin'
admin.site.site_title = 'Aka-Uka Kafe'
admin.site.index_title = "Tizimning barcha ma'lumotlari"


@admin.register(Employee)
class EmployeeAdmin(admin.ModelAdmin):
    form = EmployeeAdminForm
    list_display = ('first_name', 'last_name', 'phone', 'role', 'has_password', 'is_frozen', 'n_orders', 'created_at')
    list_filter = ('role', 'is_frozen')
    search_fields = ('first_name', 'last_name', 'phone')
    list_editable = ('is_frozen',)

    @admin.display(boolean=True, description='Parol')
    def has_password(self, obj):
        return bool(obj.password)

    @admin.display(description='Buyurtmalar')
    def n_orders(self, obj):
        return obj.orders.count()


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'emoji', 'n_products')
    search_fields = ('name',)

    @admin.display(description='Mahsulotlar')
    def n_products(self, obj):
        return obj.products.count()


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ('name', 'category', 'cost_price', 'price', 'profit', 'is_active')
    list_filter = ('category', 'is_active')
    search_fields = ('name', 'category__name')
    list_editable = ('is_active',)
    list_per_page = 100


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    fields = ('product', 'name', 'price', 'cost', 'qty', 'line_total')
    readonly_fields = ('line_total',)

    @admin.display(description='Summa')
    def line_total(self, obj):
        return obj.subtotal if obj.pk else '—'


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('id', 'created_at', 'employee', 'order_type', 'payment', 'is_paid', 'is_cancelled', 'parent', 'delivery_fee', 'total')
    list_filter = ('is_paid', 'is_cancelled', 'order_type', 'payment', 'employee')
    search_fields = ('id', 'note', 'employee__first_name', 'employee__last_name')
    date_hierarchy = 'created_at'
    readonly_fields = ('created_at',)
    raw_id_fields = ('parent',)
    inlines = [OrderItemInline]
    list_per_page = 100


@admin.register(OrderItem)
class OrderItemAdmin(admin.ModelAdmin):
    list_display = ('order', 'name', 'qty', 'price', 'cost', 'order_date')
    search_fields = ('name', 'order__id')
    list_filter = ('order__created_at',)
    raw_id_fields = ('order', 'product')
    list_per_page = 100

    @admin.display(description='Sana', ordering='order__created_at')
    def order_date(self, obj):
        return obj.order.created_at


@admin.register(Expense)
class ExpenseAdmin(admin.ModelAdmin):
    list_display = ('name', 'amount', 'date', 'note')
    list_filter = ('date',)
    search_fields = ('name', 'note')
    date_hierarchy = 'date'


@admin.register(Setting)
class SettingAdmin(admin.ModelAdmin):
    list_display = ('__str__', 'cancel_minutes', 'delivery_enabled', 'delivery_fee', 'courier_pay', 'delivery_free_from', 'track_cost')

    def has_add_permission(self, request):
        return not Setting.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(PasswordChange)
class PasswordChangeAdmin(admin.ModelAdmin):
    list_display = ('employee', 'created_at')
    readonly_fields = ('created_at',)
    date_hierarchy = 'created_at'
