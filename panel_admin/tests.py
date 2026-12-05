import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from core.models import Category, Employee, Order, OrderItem, Product
from core.permissions import SESSION_KEY

PNG = (b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89'
       b'\x00\x00\x00\rIDATx\x9cc\xf8\xff\xff?\x00\x05\xfe\x02\xfe\xa7\x9a\xa0\xa0\x00\x00\x00\x00IEND\xaeB`\x82')


@override_settings(MEDIA_ROOT=tempfile.mkdtemp(), ALLOWED_HOSTS=['*'])
class AdminPanelTests(TestCase):
    def setUp(self):
        self.admin = Employee.objects.create(first_name='Ad', last_name='Min', phone='+998 90 000 00 01', role='admin')
        self.seller = Employee.objects.create(first_name='Sel', last_name='Ler', phone='+998 90 000 00 02', role='seller')
        s = self.client.session
        s[SESSION_KEY] = self.admin.pk
        s.save()
        self.cat = Category.objects.create(name='Kat', emoji='x')
        self.prod = Product.objects.create(category=self.cat, name='Mah', price=10000, emoji='x')
        o = Order.objects.create(employee=self.seller, total=20000)
        OrderItem.objects.create(order=o, product=self.prod, name='Mah', price=10000, qty=2)
        Order.objects.create(employee=self.seller, total=5000, is_paid=False)
        Order.objects.create(employee=self.seller, total=7000, is_cancelled=True)

    def test_all_pages_open(self):
        for u in ['/panel/', '/panel/orders/', '/panel/orders/?status=paid', '/panel/orders/?status=unpaid',
                  '/panel/orders/?status=cancelled', '/panel/orders/?q=Sel', '/panel/orders/?q=%231',
                  '/panel/orders/?start=2020-01-01&end=2099-01-01', '/panel/sellers/', '/panel/settings/',
                  '/panel/category/', '/panel/product/', '/panel/user/', '/panel/category/add/',
                  '/panel/product/add/', '/panel/user/add/', f'/panel/product/{self.prod.pk}/edit/',
                  f'/panel/category/{self.cat.pk}/delete/']:
            self.assertEqual(self.client.get(u).status_code, 200, u)

    def test_orders_filters(self):
        self.assertEqual(len(self.client.get('/panel/orders/').context['orders']), 3)
        self.assertEqual(len(self.client.get('/panel/orders/?status=paid').context['orders']), 1)
        self.assertEqual(len(self.client.get('/panel/orders/?status=unpaid').context['orders']), 1)
        self.assertEqual(len(self.client.get('/panel/orders/?status=cancelled').context['orders']), 1)

    def test_category_and_product_with_image(self):
        r = self.client.post('/panel/category/add/', {'name': 'Yangi', 'emoji': 'y',
                             'image': SimpleUploadedFile('c.png', PNG, 'image/png')})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(Category.objects.get(name='Yangi').image.name.startswith('categories/'))
        r = self.client.post('/panel/product/add/', {'category': self.cat.pk, 'name': 'Yangi mah', 'cost_price': 300, 'price': 500,
                             'emoji': 'y', 'is_active': 'on', 'image': SimpleUploadedFile('p.png', PNG, 'image/png')})
        self.assertEqual(r.status_code, 302)
        p = Product.objects.get(name='Yangi mah')
        self.assertTrue(p.image.name.startswith('products/'))
        # rasmsiz tahrirlash eski rasmni saqlaydi, "clear" olib tashlaydi
        self.client.post(f'/panel/product/{p.pk}/edit/', {'category': self.cat.pk, 'name': 'Yangi mah', 'cost_price': 300, 'price': 600,
                         'emoji': 'y', 'is_active': 'on'})
        p.refresh_from_db()
        self.assertEqual(p.price, 600)
        self.assertTrue(p.image.name)
        self.client.post(f'/panel/product/{p.pk}/edit/', {'category': self.cat.pk, 'name': 'Yangi mah', 'cost_price': 300, 'price': 600,
                         'emoji': 'y', 'is_active': 'on', 'image-clear': 'on'})
        p.refresh_from_db()
        self.assertFalse(p.image.name)

    def test_user_crud_and_self_delete_guard(self):
        r = self.client.post('/panel/user/add/', {'first_name': 'Yan', 'last_name': 'gi', 'phone': '91 222 33 44',
                             'role': 'seller', 'password': '1234'})
        self.assertEqual(r.status_code, 302)
        u = Employee.objects.get(first_name='Yan')
        self.assertEqual(u.phone, '+998 91 222 33 44')
        self.client.post(f'/panel/user/{u.pk}/delete/')
        self.assertFalse(Employee.objects.filter(pk=u.pk).exists())
        # o'zini o'chira olmaydi
        self.client.post(f'/panel/user/{self.admin.pk}/delete/')
        self.assertTrue(Employee.objects.filter(pk=self.admin.pk).exists())

    def test_category_with_products_cannot_be_deleted(self):
        self.client.post(f'/panel/category/{self.cat.pk}/delete/')
        self.assertTrue(Category.objects.filter(pk=self.cat.pk).exists())

    def test_seller_cannot_open_admin_panel(self):
        s = self.client.session
        s[SESSION_KEY] = self.seller.pk
        s.save()
        self.assertEqual(self.client.get('/panel/').status_code, 403)

    def test_settings_save(self):
        r = self.client.post('/panel/settings/', {'cancel_minutes': '12', 'delivery_enabled': 'on',
                             'delivery_fee': '9000', 'delivery_free_from': '90000'})
        self.assertEqual(r.status_code, 302)
        from core.models import Setting
        st = Setting.get()
        self.assertEqual((st.cancel_minutes, st.delivery_fee, st.delivery_free_from, st.delivery_enabled), (12, 9000, 90000, True))


class CostPriceTests(TestCase):
    def setUp(self):
        self.admin = Employee.objects.create(first_name='Ad', last_name='Min', phone='+998 90 000 00 01', role='admin')
        self.seller = Employee.objects.create(first_name='Sel', last_name='Ler', phone='+998 90 000 00 02', role='seller')
        self.cat = Category.objects.create(name='Kat')
        self.prod = Product.objects.create(category=self.cat, name='Mah', cost_price=6000, price=10000)

    def login(self, emp):
        s = self.client.session
        s[SESSION_KEY] = emp.pk
        s.save()

    def test_admin_sets_cost_and_price(self):
        self.login(self.admin)
        r = self.client.post(f'/panel/product/{self.prod.pk}/edit/', {'category': self.cat.pk, 'name': 'Mah',
                             'cost_price': 7000, 'price': 12000, 'emoji': 'x', 'is_active': 'on'})
        self.assertEqual(r.status_code, 302)
        self.prod.refresh_from_db()
        self.assertEqual((self.prod.cost_price, self.prod.price, self.prod.profit), (7000, 12000, 5000))

    def test_seller_never_sees_cost(self):
        import json
        import re
        self.login(self.seller)
        html = self.client.get('/seller/').content.decode()
        prods = json.loads(re.search(r'id="d-prods"[^>]*>(.*?)</script>', html, re.S).group(1))
        self.assertEqual(prods[0]['price'], 10000)
        self.assertEqual(set(prods[0]), {'id', 'name', 'price', 'emoji', 'category', 'image'})
        self.assertNotIn('cost_price', html)

    def test_order_stores_cost_and_report_profit(self):
        import json
        self.login(self.seller)
        r = self.client.post('/seller/order/', json.dumps({'items': {str(self.prod.pk): 3}, 'order_type': 'takeaway',
                             'payment': 'cash'}), content_type='application/json')
        self.assertTrue(r.json()['ok'])
        it = OrderItem.objects.get()
        self.assertEqual((it.price, it.cost), (10000, 6000))
        self.prod.cost_price = 9000  # keyin tannarx o'zgarsa ham eski buyurtma foydasi o'zgarmaydi
        self.prod.save()
        self.login(self.admin)
        resp = self.client.get('/panel/finance/')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context['gross'], 12000)


class FinanceTests(TestCase):
    def setUp(self):
        import datetime
        self.admin = Employee.objects.create(first_name='Ad', last_name='Min', phone='+998 90 000 00 01', role='admin')
        self.seller = Employee.objects.create(first_name='Sel', last_name='Ler', phone='+998 90 000 00 02', role='seller')
        s = self.client.session
        s[SESSION_KEY] = self.admin.pk
        s.save()
        cat = Category.objects.create(name='K')
        p = Product.objects.create(category=cat, name='A', cost_price=6000, price=10000)
        # to'langan: 3 dona A (10000, tannarx 6000) + dostavka 5000 => tushum 35000, tannarx 18000
        o = Order.objects.create(employee=self.seller, total=35000, delivery_fee=5000, order_type='delivery')
        OrderItem.objects.create(order=o, product=p, name='A', price=10000, cost=6000, qty=3)
        # hisobga kirmaydi: to'lanmagan va bekor qilingan
        o2 = Order.objects.create(employee=self.seller, total=10000, is_paid=False)
        OrderItem.objects.create(order=o2, product=p, name='A', price=10000, cost=6000, qty=1)
        o3 = Order.objects.create(employee=self.seller, total=20000, is_cancelled=True)
        OrderItem.objects.create(order=o3, product=p, name='A', price=10000, cost=6000, qty=2)

    def test_exact_numbers(self):
        r = self.client.get('/panel/finance/')
        self.assertEqual(r.status_code, 200)
        c = r.context
        self.assertEqual(c['goods'], 30000)
        self.assertEqual(c['delivery'], 5000)
        self.assertEqual(c['revenue'], 35000)
        self.assertEqual(c['cogs'], 18000)
        self.assertEqual(c['gross'], 17000)
        self.assertEqual(c['qty'], 3)
        self.assertEqual(c['orders'], 1)
        self.assertEqual(c['no_cost'], 0)
        self.assertEqual(c['rows'][0]['profit'], 12000)

    def test_other_day_empty(self):
        r = self.client.get('/panel/finance/?date=2020-01-01')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context['revenue'], 0)
        self.assertEqual(r.context['rows'], [])


class StatsPageTests(TestCase):
    def test_stats_pages(self):
        from django.conf import settings
        settings.REQUIRE_LOGIN = False
        try:
            for u in ['/panel/stats/', '/panel/stats/?date=2020-01-01', '/panel/stats/?date=bad']:
                self.assertEqual(self.client.get(u).status_code, 200, u)
        finally:
            del settings.REQUIRE_LOGIN


class FreezeUserTests(TestCase):
    def setUp(self):
        self.admin = Employee.objects.create(first_name='Ad', last_name='Min', phone='+998 90 000 00 01', role='admin')
        self.admin.set_password('adminpass'); self.admin.save()
        self.seller = Employee.objects.create(first_name='Sel', last_name='Ler', phone='+998 90 000 00 02', role='seller')
        self.seller.set_password('sellpass'); self.seller.save()

    def _login(self, emp):
        s = self.client.session
        s[SESSION_KEY] = emp.pk
        s.save()

    def test_frozen_cannot_login_and_is_kicked_out(self):
        self._login(self.seller)
        self.assertEqual(self.client.get('/seller/').status_code, 200)
        Employee.objects.filter(pk=self.seller.pk).update(is_frozen=True)
        self.assertEqual(self.client.get('/seller/').status_code, 302)  # sessiya bor edi, baribir chiqarib yuboriladi
        c2 = self.client_class()
        r = c2.post('/login/', {'username': '998900000002', 'password': 'sellpass'})
        self.assertEqual(r.status_code, 200)
        self.assertIn('muzlatilgan', r.content.decode())
        self.assertNotIn(SESSION_KEY, c2.session)

    def test_admin_toggles_and_cannot_freeze_self(self):
        self._login(self.admin)
        self.client.post(f'/panel/user/{self.seller.pk}/freeze/')
        self.seller.refresh_from_db()
        self.assertTrue(self.seller.is_frozen)
        self.client.post(f'/panel/user/{self.seller.pk}/freeze/')
        self.seller.refresh_from_db()
        self.assertFalse(self.seller.is_frozen)
        self.client.post(f'/panel/user/{self.admin.pk}/freeze/')
        self.admin.refresh_from_db()
        self.assertFalse(self.admin.is_frozen)
        self.assertEqual(self.client.get('/panel/user/').status_code, 200)


class ProductFormTests(TestCase):
    def setUp(self):
        self.admin = Employee.objects.create(first_name='Ad', last_name='Min', phone='+998 90 000 00 01', role='admin')
        s = self.client.session
        s[SESSION_KEY] = self.admin.pk
        s.save()
        from core.models import Category
        self.cat = Category.objects.create(name='Pitsa')

    def test_add_and_edit_product(self):
        from core.models import Product
        self.assertEqual(self.client.get('/panel/product/add/').status_code, 200)
        r = self.client.post('/panel/product/add/', {'category': self.cat.pk, 'name': 'Test', 'cost_price': 5000,
                                                    'price': 9000, 'emoji': '🍕', 'is_active': 'on'})
        self.assertEqual(r.status_code, 302)
        p = Product.objects.get(name='Test')
        self.assertTrue(p.is_active)
        self.assertEqual(self.client.get(f'/panel/product/{p.pk}/edit/').status_code, 200)
        self.client.post(f'/panel/product/{p.pk}/edit/', {'category': self.cat.pk, 'name': 'Test', 'cost_price': 5000,
                                                         'price': 9000, 'emoji': '🍕'})
        p.refresh_from_db()
        self.assertFalse(p.is_active)  # switch o'chirilsa yashirin bo'ladi


class CategoryFormTests(TestCase):
    def setUp(self):
        self.admin = Employee.objects.create(first_name='Ad', last_name='Min', phone='+998 90 000 00 01', role='admin')
        s = self.client.session
        s[SESSION_KEY] = self.admin.pk
        s.save()

    def test_add_and_edit_category(self):
        from core.models import Category
        self.assertEqual(self.client.get('/panel/category/add/').status_code, 200)
        r = self.client.post('/panel/category/add/', {'name': 'Salat', 'emoji': '🥗'})
        self.assertEqual(r.status_code, 302)
        c = Category.objects.get(name='Salat')
        self.assertEqual(self.client.get(f'/panel/category/{c.pk}/edit/').status_code, 200)
        self.client.post(f'/panel/category/{c.pk}/edit/', {'name': 'Salatlar', 'emoji': '🥗'})
        c.refresh_from_db()
        self.assertEqual(c.name, 'Salatlar')
        r = self.client.post('/panel/category/add/', {'name': '', 'emoji': '🥗'})
        self.assertEqual(r.status_code, 200)


class PasswordChangeTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        self.admin = Employee.objects.create(first_name='Ad', last_name='Min', phone='+998 90 000 00 01', role='admin')
        self.admin.set_password('oldpass'); self.admin.save()
        self.su = get_user_model().objects.create_superuser('boss', password='bosspass')
        s = self.client.session
        s[SESSION_KEY] = self.admin.pk
        s.save()

    def test_change_notifies_superuser(self):
        from core.models import PasswordChange
        r = self.client.post('/panel/settings/', {'action': 'password', 'current': 'wrong', 'new': 'newpass', 'repeat': 'newpass'})
        self.assertEqual(PasswordChange.objects.count(), 0)
        self.client.post('/panel/settings/', {'action': 'password', 'current': 'oldpass', 'new': 'abc', 'repeat': 'abc'})
        self.client.post('/panel/settings/', {'action': 'password', 'current': 'oldpass', 'new': 'newpass', 'repeat': 'other'})
        self.assertEqual(PasswordChange.objects.count(), 0)
        self.client.post('/panel/settings/', {'action': 'password', 'current': 'oldpass', 'new': 'newpass', 'repeat': 'newpass'})
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.check_password('newpass'))
        n = PasswordChange.objects.get()
        # super admin ko'radi
        su = self.client_class()
        su.force_login(self.su)
        page = su.get('/panel/settings/').content.decode()
        self.assertNotIn('newpass', page)  # parol hech qayerda ko'rsatilmaydi
        self.assertIn('parol almashtirildi', page)
        self.assertIn('parolini almashtirgan', su.get('/panel/').content.decode())
        # oddiy admin yangi parolni ko'rmaydi
        self.assertNotIn('newpass', self.client.get('/panel/settings/').content.decode())
        su.post('/panel/settings/', {'action': 'dismiss', 'id': n.pk})
        self.assertEqual(PasswordChange.objects.count(), 0)
        self.assertNotIn('newpass', su.get('/panel/settings/').content.decode())


class LinkedOrderTests(TestCase):
    def setUp(self):
        import json
        from core.models import Category, Product
        self.json = json
        self.sel = Employee.objects.create(first_name='Sel', last_name='Ler', phone='+998 90 000 00 02', role='seller')
        self.other = Employee.objects.create(first_name='Oth', last_name='Er', phone='+998 90 000 00 03', role='seller')
        cat = Category.objects.create(name='K')
        self.p = Product.objects.create(category=cat, name='A', price=10000, cost_price=6000)
        s = self.client.session
        s[SESSION_KEY] = self.sel.pk
        s.save()

    def _order(self, parent=None, qty=1):
        r = self.client.post('/seller/order/', self.json.dumps({'items': {str(self.p.pk): qty}, 'parent': parent}),
                             content_type='application/json')
        return r, r.json()

    def test_extra_order_links_to_root(self):
        from core.models import Order
        r, a = self._order()
        r, b = self._order(parent=a['id'], qty=2)
        self.assertTrue(b['ok'])
        self.assertEqual(Order.objects.get(pk=b['id']).parent_id, a['id'])
        # qo'shimchaga qo'shimcha ham asosiyga bog'lanadi
        r, c = self._order(parent=b['id'])
        self.assertEqual(Order.objects.get(pk=c['id']).parent_id, a['id'])
        page = self.client.get('/seller/orders/').content.decode()
        self.assertIn('umumiy hisob', page)
        self.assertIn('40000', page)  # 10000 + 20000 + 10000
        rc = self.client.get(f"/seller/orders/{c['id']}/receipt/").content.decode()
        self.assertIn(f"#{a['id']} buyurtmaning davomi", rc)
        self.assertIn('40000', rc)
        from django.test import Client
        adm = Employee.objects.create(first_name='Ad', last_name='M', phone='+998 90 000 00 09', role='admin')
        ac = Client(); sess = ac.session; sess[SESSION_KEY] = adm.pk; sess.save()
        ap = ac.get('/panel/orders/').content.decode()
        self.assertIn("ga qo'shimcha", ap)
        self.assertIn("ta qo'shimcha", ap)
        self.assertEqual(self.client.get(f"/seller/?parent={a['id']}").status_code, 200)

    def test_cannot_link_foreign_or_cancelled(self):
        from core.models import Order
        r, a = self._order()
        Order.objects.filter(pk=a['id']).update(employee=self.other)
        r, b = self._order(parent=a['id'])
        self.assertEqual(r.status_code, 400)
        Order.objects.filter(pk=a['id']).update(employee=self.sel, is_cancelled=True)
        r, b = self._order(parent=a['id'])
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.client.get(f"/seller/?parent={a['id']}").status_code, 200)  # noto'g'ri bo'lsa e'tiborsiz


class SellerSearchTests(TestCase):
    def setUp(self):
        import json
        from core.models import Category, Product
        self.json = json
        self.sel = Employee.objects.create(first_name='Sel', last_name='Ler', phone='+998 90 000 00 02', role='seller')
        cat = Category.objects.create(name='K')
        self.p = Product.objects.create(category=cat, name='A', price=10000, cost_price=6000)
        s = self.client.session
        s[SESSION_KEY] = self.sel.pk
        s.save()

    def _order(self, paid):
        r = self.client.post('/seller/order/', self.json.dumps({'items': {str(self.p.pk): 1}, 'is_paid': paid}),
                             content_type='application/json')
        return r.json()['id']

    def test_search_and_pay(self):
        from core.models import Order
        a, b = self._order(False), self._order(True)
        page = self.client.get(f'/seller/orders/?q={a}').content.decode()
        self.assertIn(f'#{a} ', page)
        self.assertIn("To'lanishi kerak", page)
        self.assertIn(f'data-id="{a}"', page)
        self.assertNotIn(f'data-id="{b}"', page)  # boshqa buyurtma ko'rinmasin
        self.assertIn('Buyurtma raqami', page)
        self.assertIn('topilmadi', self.client.get('/seller/orders/?q=99999').content.decode())
        r = self.client.post(f'/seller/orders/{a}/pay/', {'q': str(a)})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r['Location'].endswith(f'?q={a}'))
        self.assertTrue(Order.objects.get(pk=a).is_paid)
        self.assertIn('Hammasi to', self.client.get(f'/seller/orders/?q={a}').content.decode())


class SuperAdminTests(TestCase):
    def test_all_models_open_in_django_admin(self):
        from django.contrib.auth import get_user_model
        from core.models import Category, Expense, Order, PasswordChange, Product, Setting
        su = get_user_model().objects.create_superuser('boss', password='bosspass')
        self.client.force_login(su)
        emp = Employee.objects.create(first_name='A', last_name='B', phone='+998 90 111 11 11', role='seller')
        cat = Category.objects.create(name='K')
        p = Product.objects.create(category=cat, name='P', price=2000, cost_price=1000)
        o = Order.objects.create(employee=emp, total=2000)
        OrderItem.objects.create(order=o, product=p, name='P', price=2000, cost=1000, qty=1)
        Expense.objects.create(name='X', amount=5)
        Setting.get()
        PasswordChange.objects.create(employee=emp)
        for m in ['employee', 'category', 'product', 'order', 'orderitem', 'expense', 'setting', 'passwordchange']:
            self.assertEqual(self.client.get(f'/admin/core/{m}/').status_code, 200, m)
        self.assertEqual(self.client.get(f'/admin/core/order/{o.pk}/change/').status_code, 200)
        self.assertEqual(self.client.get(f'/admin/core/employee/{emp.pk}/change/').status_code, 200)
        self.assertEqual(self.client.get('/admin/').status_code, 200)


class FinanceFixesTests(TestCase):
    """Sof foyda, kuryer haqi, to'langan kun bo'yicha hisob, qaytarilgan pul, bir xil nomli mahsulotlar."""
    def setUp(self):
        import datetime
        from django.utils import timezone
        from core.models import Category, Expense, Product
        self.today = timezone.localdate()
        self.yday = self.today - datetime.timedelta(days=1)
        self.emp = Employee.objects.create(first_name='A', last_name='B', phone='+998 90 000 00 09', role='admin')
        s = self.client.session; s[SESSION_KEY] = self.emp.pk; s.save()
        cat = Category.objects.create(name='K')
        self.p1 = Product.objects.create(category=cat, name='Burger', price=10000, cost_price=6000)
        self.p2 = Product.objects.create(category=cat, name='Burger', price=12000, cost_price=7000)
        self.Expense = Expense

    def mk(self, p, qty=1, **kw):
        o = Order.objects.create(employee=self.emp, total=p.price * qty + kw.get('delivery_fee', 0), **kw)
        OrderItem.objects.create(order=o, product=p, name=p.name, price=p.price, cost=p.cost_price, qty=qty)
        return o

    def test_net_profit_with_courier_and_expenses(self):
        from panel_admin.views import finance
        self.mk(self.p1, 2, order_type='delivery', delivery_fee=5000, courier_cost=3000)
        self.Expense.objects.create(name='Ijara', amount=4000, date=self.today)
        f = finance(self.today, self.today)
        self.assertEqual(f['revenue'], 25000)
        self.assertEqual(f['gross'], 13000)
        self.assertEqual(f['courier'], 3000)
        self.assertEqual(f['expenses'], 4000)
        self.assertEqual(f['net'], 6000)

    def test_revenue_goes_to_paid_day(self):
        from panel_admin.views import finance
        from django.utils import timezone
        o = self.mk(self.p1, is_paid=False)
        Order.objects.filter(pk=o.pk).update(created_at=timezone.now() - __import__('datetime').timedelta(days=1))
        self.assertEqual(finance(self.today, self.today)['revenue'], 0)
        self.assertEqual(finance(self.today, self.today)['unpaid'], 0)  # kechagi qarz bugungi "unpaid" emas
        self.client.post(f'/seller/orders/{o.pk}/pay/')  # admin sessiyasi ruxsat bermaydi, shuning uchun to'g'ridan
        Order.objects.filter(pk=o.pk).update(is_paid=True, paid_at=timezone.now())
        self.assertEqual(finance(self.today, self.today)['revenue'], 10000)
        self.assertEqual(finance(self.yday, self.yday)['revenue'], 0)

    def test_refund_reported_not_in_revenue(self):
        from panel_admin.views import finance
        from django.utils import timezone
        o = self.mk(self.p1)
        Order.objects.filter(pk=o.pk).update(is_cancelled=True, cancelled_at=timezone.now())
        f = finance(self.today, self.today)
        self.assertEqual((f['revenue'], f['refunded'], f['refunded_n']), (0, 10000, 1))

    def test_same_name_products_not_merged(self):
        self.mk(self.p1); self.mk(self.p2)
        r = self.client.get('/panel/finance/')
        self.assertEqual(len(r.context['rows']), 2)

    def test_orders_sums_not_limited_to_300(self):
        for _ in range(305):
            Order.objects.create(employee=self.emp, total=1000)
        r = self.client.get('/panel/orders/')
        self.assertEqual(r.context['sum_total'], 305000)
        self.assertEqual(len(r.context['orders']), 300)
        self.assertTrue(r.context['truncated'])

    def test_expense_pages(self):
        r = self.client.post('/panel/expense/add/', {'name': 'Gaz', 'amount': 500, 'date': str(self.today), 'note': ''})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.client.get('/panel/expense/').status_code, 200)
        self.assertEqual(self.client.get('/panel/finance/').status_code, 200)
        self.assertEqual(self.client.get('/panel/').status_code, 200)


class TrackCostToggleTests(TestCase):
    def setUp(self):
        from core.models import Category, Product
        self.emp = Employee.objects.create(first_name='A', last_name='B', phone='+998 90 000 00 77', role='admin')
        s = self.client.session; s[SESSION_KEY] = self.emp.pk; s.save()
        p = Product.objects.create(category=Category.objects.create(name='K'), name='A', price=10000, cost_price=6000)
        o = Order.objects.create(employee=self.emp, total=20000)
        OrderItem.objects.create(order=o, product=p, name='A', price=10000, cost=6000, qty=2)

    def test_on_subtracts_cost(self):
        c = self.client.get('/panel/finance/').context
        self.assertEqual((c['cogs'], c['gross'], c['net']), (12000, 8000, 8000))
        self.assertFalse(c['cost_off'])

    def test_off_keeps_everything_else_and_warns(self):
        r = self.client.post('/panel/settings/', {'action': 'settings', 'cancel_minutes': '10'})  # track_cost yuborilmadi = o'chiq
        self.assertEqual(r.status_code, 302)
        page = self.client.get('/panel/finance/')
        c = page.context
        self.assertEqual((c['revenue'], c['cogs'], c['gross'], c['net']), (20000, 0, 20000, 20000))
        self.assertTrue(c['cost_off'])
        self.assertIn("Tannarx hisobi o'chirilgan", page.content.decode())
        self.assertIn("Tannarx hisobi o'chirilgan", self.client.get('/panel/').content.decode())

    def test_turn_back_on(self):
        self.client.post('/panel/settings/', {'cancel_minutes': '10'})
        self.client.post('/panel/settings/', {'cancel_minutes': '10', 'track_cost': 'on'})
        self.assertEqual(self.client.get('/panel/finance/').context['cogs'], 12000)


class MonthlyFinanceTests(TestCase):
    def setUp(self):
        from django.utils import timezone
        from core.models import Category, Expense, Product
        self.emp = Employee.objects.create(first_name='A', last_name='B', phone='+998 90 000 00 88', role='admin')
        s = self.client.session; s[SESSION_KEY] = self.emp.pk; s.save()
        self.today = timezone.localdate()
        p = Product.objects.create(category=Category.objects.create(name='K'), name='A', price=10000, cost_price=6000)
        o = Order.objects.create(employee=self.emp, total=20000)
        OrderItem.objects.create(order=o, product=p, name='A', price=10000, cost=6000, qty=2)
        Expense.objects.create(name='Svet', amount=3000, date=self.today)

    def test_month_view_totals(self):
        r = self.client.get('/panel/finance/?period=month')
        self.assertEqual(r.status_code, 200)
        c = r.context
        self.assertEqual((c['revenue'], c['cogs'], c['gross'], c['expenses'], c['net']), (20000, 12000, 8000, 3000, 5000))
        self.assertEqual(len(c['daily']), 1)
        self.assertEqual(c['start'].day, 1)

    def test_other_month_and_bad_value(self):
        self.assertEqual(self.client.get('/panel/finance/?period=month&month=2020-01').context['revenue'], 0)
        self.assertEqual(self.client.get('/panel/finance/?period=month&month=xx').status_code, 200)
        self.assertEqual(self.client.get('/panel/finance/').context['period'], 'day')


class CostOffIgnoresEverythingTests(TestCase):
    def test_entered_costs_ignored_when_off_and_used_when_on(self):
        from core.models import Category, Product, Setting
        emp = Employee.objects.create(first_name='A', last_name='B', phone='+998 90 000 00 66', role='admin')
        s = self.client.session; s[SESSION_KEY] = emp.pk; s.save()
        p = Product.objects.create(category=Category.objects.create(name='K'), name='A', price=10000, cost_price=7000)
        o = Order.objects.create(employee=emp, total=10000)
        OrderItem.objects.create(order=o, product=p, name='A', price=10000, cost=7000, qty=1)
        Setting.objects.update_or_create(pk=1, defaults={'track_cost': False})
        for url in ['/panel/', '/panel/finance/', '/panel/finance/?period=month']:
            r = self.client.get(url)
            f = r.context.get('f')
            self.assertEqual((f['cogs'], f['gross']), (0, 10000), url)
        self.assertNotIn('Tannarx</small>', self.client.get('/panel/product/').content.decode())
        Setting.objects.filter(pk=1).update(track_cost=True)
        self.assertEqual(self.client.get('/panel/finance/').context['f']['cogs'], 7000)
        self.assertIn('Tannarx</small>', self.client.get('/panel/product/').content.decode())
