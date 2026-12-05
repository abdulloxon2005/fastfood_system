from django.conf import settings
from django.db import models
from django.utils import timezone

from .validators import validate_image_file


class Category(models.Model):
    name = models.CharField('Nomi', max_length=100)
    emoji = models.CharField('Belgi (emoji)', max_length=8, blank=True, default='🍽️')
    image = models.FileField('Rasm (ikonka)', upload_to='categories/', blank=True, validators=[validate_image_file])

    class Meta:
        verbose_name = 'Kategoriya'
        verbose_name_plural = 'Kategoriyalar'
        ordering = ['name']

    def __str__(self):
        return self.name


class Product(models.Model):
    category = models.ForeignKey(Category, verbose_name='Kategoriya', on_delete=models.PROTECT, related_name='products')
    name = models.CharField('Nomi', max_length=150)
    price = models.PositiveIntegerField("Sotuv narxi (so'm)")
    cost_price = models.PositiveIntegerField("Tannarxi (so'm)", default=0)
    emoji = models.CharField('Belgi (emoji)', max_length=8, blank=True, default='🍔')
    image = models.FileField('Rasm', upload_to='products/', blank=True, validators=[validate_image_file])
    is_active = models.BooleanField('Sotuvda', default=True)

    class Meta:
        verbose_name = 'Mahsulot'
        verbose_name_plural = 'Mahsulotlar'
        ordering = ['category__name', 'name']

    @property
    def profit(self):
        return self.price - self.cost_price

    def __str__(self):
        return self.name


class Order(models.Model):
    TYPES = [('takeaway', 'Olib ketish'), ('dine_in', 'Stol uchun'), ('delivery', 'Dostavka')]
    PAYMENTS = [('cash', 'Naqd pul'), ('card', 'Karta')]

    seller = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name='Sotuvchi', on_delete=models.SET_NULL, null=True, blank=True, related_name='orders')
    employee = models.ForeignKey('Employee', verbose_name='Xodim', on_delete=models.SET_NULL, null=True, blank=True, related_name='orders')
    order_type = models.CharField('Turi', max_length=10, choices=TYPES, default='takeaway')
    payment = models.CharField('Tolov', max_length=10, choices=PAYMENTS, default='cash')
    is_paid = models.BooleanField('Tolangan', default=True)
    paid_at = models.DateTimeField("To'langan vaqti", null=True, blank=True)  # daromad shu kunga yoziladi
    is_cancelled = models.BooleanField('Bekor qilingan', default=False)
    cancelled_at = models.DateTimeField('Bekor qilingan vaqti', null=True, blank=True)
    delivery_fee = models.PositiveIntegerField('Dostavka narxi', default=0)
    courier_cost = models.PositiveIntegerField("Kuryerga to'langan haq", default=0)  # buyurtma paytidagi qiymat (xarajat)
    note = models.CharField('Izoh', max_length=255, blank=True)
    created_at = models.DateTimeField('Vaqti', auto_now_add=True)
    total = models.PositiveIntegerField('Jami', default=0)
    parent = models.ForeignKey('self', verbose_name='Asosiy buyurtma', on_delete=models.SET_NULL, null=True, blank=True, related_name='extras')

    class Meta:
        verbose_name = 'Buyurtma'
        verbose_name_plural = 'Buyurtmalar'
        ordering = ['-created_at']

    def save(self, *args, **kwargs):
        # to'langan buyurtmada to'langan vaqti doim bo'lsin (hisobotlar shunga tayanadi)
        if self.is_paid and not self.paid_at:
            self.paid_at = timezone.now()
            if kwargs.get('update_fields') is not None:
                kwargs['update_fields'] = list(kwargs['update_fields']) + ['paid_at']
        super().save(*args, **kwargs)

    def __str__(self):
        return f'#{self.pk}'


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True)
    name = models.CharField(max_length=150)
    price = models.PositiveIntegerField()
    cost = models.PositiveIntegerField(default=0)  # sotilgan paytdagi tannarx (sotuvchiga ko'rsatilmaydi)
    qty = models.PositiveIntegerField()

    @property
    def subtotal(self):
        return self.price * self.qty

class Employee(models.Model):
    ROLES = [('seller', 'Sotuvchi'), ('admin', 'Admin')]

    first_name = models.CharField('Ism', max_length=80)
    last_name = models.CharField('Familiya', max_length=80)
    phone = models.CharField('Telefon raqami', max_length=20, unique=True)
    role = models.CharField('Roli', max_length=10, choices=ROLES, default='seller')
    password = models.CharField('Parol (shifrlangan)', max_length=128, blank=True)
    is_frozen = models.BooleanField('Muzlatilgan', default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Foydalanuvchi'
        verbose_name_plural = 'Foydalanuvchilar'
        ordering = ['-created_at']

    def set_password(self, raw):
        from django.contrib.auth.hashers import make_password
        self.password = make_password(raw)

    def check_password(self, raw):
        from django.contrib.auth.hashers import check_password
        return bool(self.password) and check_password(raw, self.password)

    def __str__(self):
        return f'{self.first_name} {self.last_name}'


class Setting(models.Model):
    """Yagona (singleton) sozlamalar qatori."""
    cancel_minutes = models.PositiveIntegerField('Buyurtmani bekor qilish vaqti (daqiqa)', default=10)
    delivery_enabled = models.BooleanField('Dostavka yoqilgan', default=True)
    delivery_fee = models.PositiveIntegerField("Kuryer narxi (so'm)", default=0)
    track_cost = models.BooleanField("Tannarx hisobi yoqilgan", default=True)
    courier_pay = models.PositiveIntegerField("Kuryerga to'lanadigan haq (har dostavka uchun, so'm)", default=0)
    delivery_free_from = models.PositiveIntegerField("Shu summadan boshlab dostavka bepul (0 = o'chirilgan)", default=0)

    def delivery_for(self, items_total):
        """Savat summasiga qarab kuryer narxini qaytaradi."""
        if self.delivery_free_from and items_total >= self.delivery_free_from:
            return 0
        return self.delivery_fee

    def __str__(self):
        return 'Tizim sozlamalari'

    class Meta:
        verbose_name = 'Sozlama'
        verbose_name_plural = 'Sozlamalar'

    @classmethod
    def get(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj



class Expense(models.Model):
    """Qo'shimcha xarajatlar (ijara, maosh, kommunal va h.k.) — sof foyda hisobi uchun."""
    name = models.CharField('Nomi', max_length=150)
    amount = models.PositiveIntegerField("Summasi (so'm)")
    date = models.DateField('Sana', default=timezone.localdate)
    note = models.CharField('Izoh', max_length=255, blank=True)

    class Meta:
        verbose_name = 'Xarajat'
        verbose_name_plural = 'Xarajatlar'
        ordering = ['-date', '-id']

    def __str__(self):
        return f'{self.name} — {self.amount}'


class PasswordChange(models.Model):
    """Admin o'z parolini almashtirganda super adminga xabar. Parolning o'zi HECH QACHON saqlanmaydi."""
    employee = models.ForeignKey(Employee, verbose_name='Admin', on_delete=models.CASCADE, related_name='password_changes')
    created_at = models.DateTimeField('Vaqti', auto_now_add=True)

    class Meta:
        verbose_name = "Parol o'zgarishi"
        verbose_name_plural = "Parol o'zgarishlari"
        ordering = ['-created_at']



class LoginAttempt(models.Model):
    """Login urinishlarini cheklash (brute-force himoyasi). key: 'ph:<raqamlar>' yoki 'ip:<manzil>'."""
    key = models.CharField(max_length=80, unique=True)
    fails = models.PositiveIntegerField(default=0)
    last_fail = models.DateTimeField(default=timezone.now)
    blocked_until = models.DateTimeField(null=True, blank=True)
