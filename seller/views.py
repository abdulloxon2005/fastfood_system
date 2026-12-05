import datetime
import json

from django.contrib import messages
from django.db import transaction
from django.db.models import Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.models import Category, Order, OrderItem, Product, Setting
from core.permissions import get_employee, seller_required


def _link_target(request, pk):
    """Qo'shimcha buyurtma bog'lanadigan ASOSIY buyurtma: o'zining, bugungi, bekor qilinmagan. Aks holda None."""
    try:
        pk = int(pk)
    except (TypeError, ValueError):
        return None
    qs = Order.objects.filter(created_at__date=timezone.localdate(), is_cancelled=False)
    emp = get_employee(request)
    if emp:
        qs = qs.filter(employee=emp)
    o = qs.select_related('parent').filter(pk=pk).first()
    return (o.parent or o) if o else None


def today_total(request=None):
    """Bugun kassaga TUSHGAN pul (faqat to'langan, bekor qilinmagan). Sotuvchi uchun faqat o'ziniki, admin uchun hammasi.
    Admin hisobotlari bilan bir xil ta'rif: to'langan kun bo'yicha."""
    qs = Order.objects.filter(paid_at__date=timezone.localdate(), is_paid=True, is_cancelled=False)
    emp = get_employee(request) if request is not None else None
    if emp:
        qs = qs.filter(employee=emp)
    return qs.aggregate(s=Sum('total'))['s'] or 0


@seller_required
def index(request):
    categories = [{'id': c.id, 'name': c.name, 'emoji': c.emoji, 'image': c.image.url if c.image else ''} for c in Category.objects.filter(products__is_active=True).distinct()]
    products = [
        {'id': p.id, 'name': p.name, 'price': p.price, 'emoji': p.emoji, 'category': p.category_id,
         'image': p.image.url if p.image else ''}
        for p in Product.objects.filter(is_active=True)
    ]
    parent = _link_target(request, request.GET.get('parent'))
    return render(request, 'seller/index.html', {
        'parent_id': parent.id if parent else None,
        'categories': categories, 'products': products, 'today_total': today_total(request),
        'delivery': {'enabled': Setting.get().delivery_enabled, 'fee': Setting.get().delivery_fee,
                     'free_from': Setting.get().delivery_free_from},
        'active': 'pos',
    })


@seller_required
@require_POST
def order_create(request):
    try:
        data = json.loads(request.body)
        cart = {int(k): int(v) for k, v in data.get('items', {}).items() if int(v) > 0}
    except (ValueError, TypeError, AttributeError):
        return JsonResponse({'ok': False, 'error': "Noto'g'ri ma'lumot"}, status=400)
    products = Product.objects.filter(id__in=cart, is_active=True)
    if not cart or not products:
        return JsonResponse({'ok': False, 'error': "Savat bo'sh"}, status=400)
    order_type = data.get('order_type')
    payment = data.get('payment')
    st = Setting.get()
    if order_type == 'delivery' and not st.delivery_enabled:
        return JsonResponse({'ok': False, 'error': "Dostavka o'chirilgan"}, status=400)
    parent = None
    if data.get('parent'):
        parent = _link_target(request, data.get('parent'))
        if not parent:
            return JsonResponse({'ok': False, 'error': "Asosiy buyurtma topilmadi yoki bekor qilingan"}, status=400)
    paid = data.get('is_paid', True) in (True, 1, 'true', '1')
    with transaction.atomic():
        order = Order.objects.create(
            parent=parent,
            employee=get_employee(request),
            order_type=order_type if order_type in dict(Order.TYPES) else 'takeaway',
            payment=payment if payment in dict(Order.PAYMENTS) else 'cash',
            is_paid=paid,
            paid_at=timezone.now() if paid else None,
            note=str(data.get('note', ''))[:255],
        )
        total = 0
        for p in products:
            qty = cart[p.id]
            OrderItem.objects.create(order=order, product=p, name=p.name, price=p.price, cost=p.cost_price, qty=qty)
            total += p.price * qty
        fee = st.delivery_for(total) if order.order_type == 'delivery' else 0
        order.delivery_fee = fee
        order.courier_cost = st.courier_pay if order.order_type == 'delivery' else 0
        order.total = total + fee
        order.save()
    return JsonResponse({'ok': True, 'id': order.id, 'parent': parent.id if parent else None, 'total': order.total, 'today_total': today_total(request)})


def _group(rows):
    """Asosiy buyurtmalar (yangisi birinchi), har birining ostida qo'shimchalari (eskisi birinchi)."""
    ids = {o.id for o in rows}
    extras = {}
    for o in rows:
        if o.parent_id in ids:
            extras.setdefault(o.parent_id, []).append(o)
    out = []
    for o in rows:
        if o.parent_id in ids:
            continue
        ex = sorted(extras.get(o.id, []), key=lambda x: x.created_at)
        o.is_extra, o.n_extras = False, len(ex)
        o.group_total = o.total * (not o.is_cancelled) + sum(e.total for e in ex if not e.is_cancelled)
        out.append(o)
        for e in ex:
            e.is_extra, e.n_extras, e.group_total = True, 0, 0
            out.append(e)
    return out


@seller_required
def orders(request):
    qs = Order.objects.filter(created_at__date=timezone.localdate()).prefetch_related('items')
    emp = get_employee(request)
    if emp:
        qs = qs.filter(employee=emp)
    rows = list(qs)
    unpaid_today = sum(o.total for o in rows if not o.is_cancelled and not o.is_paid)
    q = (request.GET.get('q') or '').strip().lstrip('#')
    found = None
    if q:
        # raqam bo'yicha qidiruv: topilgan buyurtma va u bilan bog'langan (asosiy + qo'shimcha) buyurtmalar
        m = next((o for o in rows if str(o.id) == q), None)
        found = bool(m)
        root = (m.parent_id or m.id) if m else None
        rows = [o for o in rows if m and (o.id == root or o.parent_id == root)]
    qs = _group(rows)
    minutes = Setting.get().cancel_minutes
    now = timezone.now()
    for o in qs:
        left = o.created_at + datetime.timedelta(minutes=minutes) - now
        o.can_cancel = not o.is_cancelled and left.total_seconds() > 0
        o.left_min = int(left.total_seconds() // 60) + 1 if o.can_cancel else 0
    return render(request, 'seller/orders.html', {
        'orders': qs, 'cancel_minutes': minutes,
        'count': sum(1 for o in qs if not o.is_cancelled),
        'total': today_total(request), 'today_total': today_total(request), 'active': 'orders',
        'q': q, 'found': found,
        'unpaid_sum': sum(o.total for o in qs if not o.is_cancelled and not o.is_paid),
        'unpaid_today': unpaid_today,
    })


@seller_required
@require_POST
def mark_paid(request, pk):
    qs = Order.objects.all()
    emp = get_employee(request)
    if emp:
        qs = qs.filter(employee=emp)
    order = get_object_or_404(qs, pk=pk, is_cancelled=False)
    if not order.is_paid:
        order.is_paid = True
        order.paid_at = timezone.now()  # daromad to'langan kunga yoziladi
        order.save(update_fields=['is_paid', 'paid_at'])
    q = ''.join(ch for ch in request.POST.get('q', '') if ch.isdigit())[:12]
    return redirect(f"{reverse('seller:orders')}?q={q}" if q else 'seller:orders')


@seller_required
@require_POST
def cancel_order(request, pk):
    qs = Order.objects.all()
    emp = get_employee(request)
    if emp:
        qs = qs.filter(employee=emp)
    order = get_object_or_404(qs, pk=pk)
    limit = order.created_at + datetime.timedelta(minutes=Setting.get().cancel_minutes)
    if order.is_cancelled:
        messages.info(request, f'#{order.id} allaqachon bekor qilingan.')
    elif timezone.now() > limit:
        messages.error(request, f'#{order.id} buyurtmani bekor qilish vaqti tugagan.')
    else:
        order.is_cancelled = True
        order.cancelled_at = timezone.now()
        order.save(update_fields=['is_cancelled', 'cancelled_at'])
        n = 0
        if order.parent_id is None:
            # asosiy buyurtma bekor bo'lsa, unga bog'langan qo'shimchalar ham bekor bo'ladi (hisob chalkashmasin)
            n = order.extras.filter(is_cancelled=False).update(is_cancelled=True, cancelled_at=timezone.now())
        messages.success(request, f'#{order.id} buyurtma bekor qilindi.' + (f" Unga bog'langan {n} ta qo'shimcha ham bekor qilindi." if n else ''))
    return redirect('seller:orders')


def _group_info(o):
    """Chekda: bu buyurtma qaysi asosiy buyurtmaga bog'langani va butun guruh summasi."""
    root = o.parent or o
    members = [root] + list(root.extras.all())
    live = [m for m in members if not m.is_cancelled]
    if len(members) < 2:
        return None
    return {'root': root.id, 'is_extra': o.parent_id is not None, 'total': sum(m.total for m in live), 'count': len(live)}


@seller_required
def receipt(request, pk):
    qs = Order.objects.prefetch_related('items')
    emp = get_employee(request)
    if emp:
        qs = qs.filter(employee=emp)
    return render(request, 'seller/receipt.html', {'o': (o := get_object_or_404(qs, pk=pk)), 'subtotal': o.total - o.delivery_fee, 'group': _group_info(o), 'embed': request.GET.get('embed') == '1'})
