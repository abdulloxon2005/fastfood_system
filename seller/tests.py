import json

from django.test import TestCase
from django.utils import timezone

from core.models import Category, Employee, Order, Product, Setting
from core.permissions import PWV_KEY, SESSION_KEY, pw_version


class SellerMoneyTests(TestCase):
    def setUp(self):
        self.emp = Employee.objects.create(first_name='S', last_name='L', phone='+998 90 111 22 33', role='seller')
        self.emp.set_password('pass1234'); self.emp.save()
        s = self.client.session; s[SESSION_KEY] = self.emp.pk; s[PWV_KEY] = pw_version(self.emp); s.save()
        cat = Category.objects.create(name='K')
        self.p = Product.objects.create(category=cat, name='A', price=10000, cost_price=6000)
        st = Setting.get(); st.delivery_fee = 5000; st.courier_pay = 3000; st.save()

    def order(self, **kw):
        body = {'items': {str(self.p.id): 2}, 'order_type': 'takeaway', 'payment': 'cash', **kw}
        r = self.client.post('/seller/order/', json.dumps(body), content_type='application/json')
        self.assertEqual(r.status_code, 200, r.content)
        return r.json()

    def test_paid_order_has_paid_at_and_today_total(self):
        d = self.order()
        o = Order.objects.get(pk=d['id'])
        self.assertTrue(o.is_paid and o.paid_at)
        self.assertEqual(d['today_total'], 20000)

    def test_unpaid_not_in_cash_until_paid(self):
        d = self.order(is_paid=False)
        o = Order.objects.get(pk=d['id'])
        self.assertIsNone(o.paid_at)
        self.assertEqual(d['today_total'], 0)
        self.client.post(f'/seller/orders/{o.pk}/pay/')
        o.refresh_from_db()
        self.assertTrue(o.is_paid and o.paid_at)

    def test_string_false_is_unpaid(self):
        d = self.order(is_paid='false')
        self.assertFalse(Order.objects.get(pk=d['id']).is_paid)

    def test_courier_cost_snapshot(self):
        d = self.order(order_type='delivery')
        o = Order.objects.get(pk=d['id'])
        self.assertEqual((o.delivery_fee, o.courier_cost, o.total), (5000, 3000, 25000))
        Setting.objects.update(courier_pay=9999)
        o.refresh_from_db()
        self.assertEqual(o.courier_cost, 3000)  # keyingi o'zgarish eski buyurtmaga ta'sir qilmaydi

    def test_cancelling_parent_cancels_extras(self):
        a = self.order()['id']
        b = self.order(parent=a)['id']
        self.client.post(f'/seller/orders/{a}/cancel/')
        self.assertTrue(Order.objects.get(pk=b).is_cancelled)

    def test_cancelling_extra_keeps_parent(self):
        a = self.order()['id']
        b = self.order(parent=a)['id']
        self.client.post(f'/seller/orders/{b}/cancel/')
        self.assertFalse(Order.objects.get(pk=a).is_cancelled)


class SessionSecurityTests(TestCase):
    def test_password_change_ends_old_sessions(self):
        emp = Employee.objects.create(first_name='S', last_name='L', phone='+998 90 111 22 34', role='seller')
        emp.set_password('pass1234'); emp.save()
        r = self.client.post('/login/', {'username': '998901112234', 'password': 'pass1234'})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.client.get('/seller/').status_code, 200)
        emp.set_password('newpass99'); emp.save()
        self.assertEqual(self.client.get('/seller/').status_code, 302)  # login'ga qaytaradi

    def test_cannot_delete_user_with_orders(self):
        admin = Employee.objects.create(first_name='A', last_name='D', phone='+998 90 111 22 35', role='admin')
        emp = Employee.objects.create(first_name='S', last_name='L', phone='+998 90 111 22 36', role='seller')
        Order.objects.create(employee=emp, total=1000)
        s = self.client.session; s[SESSION_KEY] = admin.pk; s.save()
        self.client.post(f'/panel/user/{emp.pk}/delete/')
        self.assertTrue(Employee.objects.filter(pk=emp.pk).exists())
