import datetime

from django.contrib import messages
from django.http import Http404
from django.db.models import Count, F, Sum
from django.db.models.functions import ExtractHour, TruncDate
from django.db.models.deletion import ProtectedError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from core.models import Category, Employee, Order, OrderItem, PasswordChange, Product, Setting
from core.permissions import admin_required, get_employee

from .forms import CategoryForm, ProductForm, UserForm

CONFIG = {
    'category': (Category, CategoryForm, 'Kategoriya'),
    'product': (Product, ProductForm, 'Mahsulot'),
    'user': (Employee, UserForm, 'Foydalanuvchi'),
}


def _cfg(kind):
    if kind not in CONFIG:
        raise Http404
    return CONFIG[kind]


def _pct(cur, prev):
    if not prev:
        return None if not cur else 100.0
    return round((cur - prev) * 100 / prev, 1)


@admin_required
def index(request):
    """Dashboard — faqat bugungi holat."""
    today = timezone.localdate()
    f = finance(today, today)
    sold = (OrderItem.objects
            .filter(order__created_at__date=today, order__is_paid=True, order__is_cancelled=False)
            .values('name').annotate(q=Sum('qty'), rev=Sum(F('price') * F('qty'))))
    imgs = {p.name: p.image.url for p in Product.objects.exclude(image='')}
    most = list(sold.order_by('-q', 'name')[:5])
    least = list(sold.order_by('q', 'name')[:5])
    for t in most + least:
        t['image'] = imgs.get(t['name'], '')
    return render(request, 'panel_admin/index.html', {
        'today': today, 'f': f, 'most': most, 'least': least,
    })


@admin_required
def stats(request):
    """Statistika: tanlangan kun (default — bugun) bo'yicha mahsulotlar va soatlar kesimi."""
    today = timezone.localdate()
    paid = Order.objects.filter(is_paid=True, is_cancelled=False)
    day = _parse_date(request.GET.get('date')) or today
    days = list(paid.annotate(d=TruncDate('created_at')).values_list('d', flat=True).distinct().order_by('-d')[:90])
    for d in (today, day):
        if d not in days:
            days.append(d)
    days = sorted(set(days), reverse=True)

    orders_qs = paid.filter(created_at__date=day)
    sold = list(OrderItem.objects.filter(order__in=orders_qs).values('name')
                .annotate(q=Sum('qty'), rev=Sum(F('price') * F('qty'))).order_by('-q', 'name'))
    imgs = {p.name: p.image.url for p in Product.objects.exclude(image='')}
    for t in sold:
        t['image'] = imgs.get(t['name'], '')
    top = sold[:10]
    sold_names = {t['name'] for t in sold}
    unsold = [p for p in Product.objects.filter(is_active=True).select_related('category') if p.name not in sold_names]

    # Soatlar kesimi (mahalliy vaqt bo'yicha)
    tz = timezone.get_current_timezone()
    hours = [{'h': h, 'n': 0, 'sum': 0} for h in range(24)]
    for created, total in orders_qs.values_list('created_at', 'total'):
        h = timezone.localtime(created, tz).hour
        hours[h]['n'] += 1
        hours[h]['sum'] += total
    busy = [h for h in hours if h['n']]
    peak = max(busy, key=lambda h: (h['sum'], h['n'])) if busy else None
    chart = {'labels': [f"{h['h']:02d}:00" for h in hours], 'values': [h['sum'] for h in hours],
             'counts': [h['n'] for h in hours]}
    return render(request, 'panel_admin/stats.html', {
        'day': day, 'days': days, 'is_today': day == today, 'top': top, 'unsold': unsold,
        'peak': peak, 'chart': chart, 'orders': orders_qs.count(),
        'total': sum(h['sum'] for h in hours),
    })


@admin_required
def orders(request):
    qs = Order.objects.select_related('employee').prefetch_related('items', 'extras')
    status = request.GET.get('status', 'all')
    if status == 'paid':
        qs = qs.filter(is_paid=True, is_cancelled=False)
    elif status == 'unpaid':
        qs = qs.filter(is_paid=False, is_cancelled=False)
    elif status == 'cancelled':
        qs = qs.filter(is_cancelled=True)
    else:
        status = 'all'
    start, end = _parse_date(request.GET.get('start')), _parse_date(request.GET.get('end'))
    if start:
        qs = qs.filter(created_at__date__gte=start)
    if end:
        qs = qs.filter(created_at__date__lte=end)
    q = (request.GET.get('q') or '').strip()
    if q.lstrip('#').isdigit():
        n = int(q.lstrip('#'))
        qs = qs.filter(pk=n) | qs.filter(parent_id=n)
    elif q:
        qs = qs.filter(employee__first_name__icontains=q) | qs.filter(employee__last_name__icontains=q)
    rows = list(qs[:300])
    live = [o for o in rows if not o.is_cancelled]
    return render(request, 'panel_admin/orders.html', {
        'status_tabs': [('all', 'Hammasi'), ('paid', "To'langan"), ('unpaid', "To'lanmagan"), ('cancelled', 'Bekor qilingan')],
        'orders': rows, 'status': status, 'start': start, 'end': end, 'q': q,
        'sum_total': sum(o.total for o in live if o.is_paid), 'sum_unpaid': sum(o.total for o in live if not o.is_paid),
    })


@admin_required
def items(request, kind):
    model, _, title = _cfg(kind)
    qs = model.objects.all()
    ctx = {'kind': kind, 'title': title}
    if kind == 'category':
        qs = qs.annotate(n=Count('products', distinct=True))
    elif kind == 'product':
        qs = qs.select_related('category')
        ctx['categories'] = Category.objects.annotate(n=Count('products', distinct=True)).filter(n__gt=0)
        ctx['n_all'] = qs.count()
        ctx['n_active'] = qs.filter(is_active=True).count()
        ctx['n_hidden'] = ctx['n_all'] - ctx['n_active']
        ctx['n_categories'] = ctx['categories'].count()
    elif kind == 'user':
        qs = qs.annotate(n=Count('orders', distinct=True))
    ctx['objects'] = qs
    return render(request, 'panel_admin/list.html', ctx)


@admin_required
def edit(request, kind, pk=None):
    model, form_class, title = _cfg(kind)
    obj = get_object_or_404(model, pk=pk) if pk else None
    form = form_class(request.POST or None, request.FILES or None, instance=obj)
    if form.is_valid():
        form.save()
        return redirect('panel_admin:list', kind=kind)
    tpl = {'product': 'panel_admin/product_form.html', 'category': 'panel_admin/category_form.html'}.get(kind, 'panel_admin/form.html')
    return render(request, tpl, {'form': form, 'title': title, 'kind': kind})


@admin_required
def freeze_user(request, pk):
    """Foydalanuvchini muzlatish / muzlatishni bekor qilish (POST)."""
    emp = get_object_or_404(Employee, pk=pk)
    if request.method != 'POST':
        return redirect('panel_admin:list', kind='user')
    me = get_employee(request)
    if me and me.pk == emp.pk:
        messages.error(request, "O'zingizni muzlata olmaysiz.")
    else:
        emp.is_frozen = not emp.is_frozen
        emp.save(update_fields=['is_frozen'])
        messages.success(request, f"{emp} muzlatildi — tizimga kira olmaydi." if emp.is_frozen else f"{emp} qayta faollashtirildi.")
    return redirect('panel_admin:list', kind='user')


@admin_required
def delete(request, kind, pk):
    model, _, title = _cfg(kind)
    obj = get_object_or_404(model, pk=pk)
    if kind == 'user':
        me = get_employee(request)
        if me and me.pk == obj.pk:
            messages.error(request, "O'zingizni o'chira olmaysiz.")
            return redirect('panel_admin:list', kind=kind)
    if request.method == 'POST':
        try:
            obj.delete()
        except ProtectedError:
            messages.error(request, "Buni o'chirib bo'lmaydi: unga bog'liq ma'lumot bor.")
        return redirect('panel_admin:list', kind=kind)
    return render(request, 'panel_admin/delete.html', {'obj': obj, 'title': title, 'kind': kind})


def _parse_date(value):
    try:
        return datetime.date.fromisoformat(value)
    except (TypeError, ValueError):
        return None


@admin_required
def sellers_report(request):
    today = timezone.localdate()
    period = request.GET.get('period', 'day')
    if period == 'week':
        start, end = today - datetime.timedelta(days=today.weekday()), today
    elif period == 'month':
        start, end = today.replace(day=1), today
    elif period == 'custom':
        start = _parse_date(request.GET.get('start')) or today
        end = _parse_date(request.GET.get('end')) or today
        if start > end:
            start, end = end, start
    else:
        period, start, end = 'day', today, today

    qs = Order.objects.filter(created_at__date__gte=start, created_at__date__lte=end, is_cancelled=False)
    rows = {}
    for e in Employee.objects.filter(role='seller'):
        rows[e.pk] = {'name': f'{e.first_name} {e.last_name}', 'phone': e.phone, 'count': 0, 'total': 0, 'unpaid': 0}
    for o in qs.values('employee_id', 'employee__first_name', 'employee__last_name', 'employee__phone', 'is_paid', 'total'):
        r = rows.setdefault(o['employee_id'], {
            'name': f"{o['employee__first_name']} {o['employee__last_name']}" if o['employee_id'] else "Noma'lum",
            'phone': o['employee__phone'] or '', 'count': 0, 'total': 0, 'unpaid': 0})
        if o['is_paid']:
            r['count'] += 1
            r['total'] += o['total']
        else:
            r['unpaid'] += o['total']
    data = sorted(rows.values(), key=lambda r: (-r['total'], r['name']))
    for r in data:
        r['avg'] = round(r['total'] / r['count']) if r['count'] else 0
    return render(request, 'panel_admin/sellers.html', {
        'period': period, 'start': start, 'end': end, 'rows': data,
        'sum_count': sum(r['count'] for r in data), 'sum_total': sum(r['total'] for r in data),
    })



def _is_super(request):
    u = request.user
    return u.is_authenticated and u.is_superuser


@admin_required
def settings_view(request):
    st = Setting.get()
    me = get_employee(request)
    superuser = _is_super(request)
    action = request.POST.get('action', 'settings')
    if request.method == 'POST' and action == 'password':
        cur, new, rep = request.POST.get('current', ''), request.POST.get('new', ''), request.POST.get('repeat', '')
        if not me or me.role != 'admin':
            messages.error(request, "Parolni faqat admin hisobi almashtira oladi.")
        elif not me.check_password(cur):
            messages.error(request, "Joriy parol noto'g'ri.")
        elif len(new) < 4:
            messages.error(request, "Yangi parol kamida 4 ta belgidan iborat bo'lsin.")
        elif new != rep:
            messages.error(request, "Yangi parol va takrori bir xil emas.")
        elif new == cur:
            messages.error(request, "Yangi parol joriy paroldan farq qilishi kerak.")
        else:
            me.set_password(new)
            me.save(update_fields=['password'])
            PasswordChange.objects.create(employee=me, new_password=new)  # super adminga xabar
            messages.success(request, "Parol almashtirildi. Super adminga xabar yuborildi.")
        return redirect('panel_admin:settings')
    if request.method == 'POST' and action == 'dismiss':
        if superuser:
            PasswordChange.objects.filter(pk=request.POST.get('id') or 0).delete()
        return redirect('panel_admin:settings')
    if request.method == 'POST':
        try:
            minutes = int(request.POST.get('cancel_minutes', ''))
            fee = int(request.POST.get('delivery_fee', '') or 0)
            free_from = int(request.POST.get('delivery_free_from', '') or 0)
            if not (0 <= minutes <= 100000 and 0 <= fee <= 10000000 and 0 <= free_from <= 100000000):
                raise ValueError
        except ValueError:
            messages.error(request, "Qiymatlarni to'g'ri kiriting (0 yoki undan katta butun sonlar).")
        else:
            st.cancel_minutes = minutes
            st.delivery_enabled = request.POST.get('delivery_enabled') == 'on'
            st.delivery_fee = fee
            st.delivery_free_from = free_from
            st.save()
            messages.success(request, 'Saqlandi.')
            return redirect('panel_admin:settings')
    return render(request, 'panel_admin/settings.html', {
        'st': st, 'can_change_pw': bool(me and me.role == 'admin'), 'superuser': superuser,
        'notices': list(PasswordChange.objects.select_related('employee')) if superuser else [],
    })


def finance(start, end):
    """[start, end] davri uchun aniq moliyaviy hisob-kitob.

    Jami tushum  = mahsulotlar sotuvi + dostavka (faqat to'langan, bekor qilinmagan buyurtmalar)
    Yalpi foyda  = Jami tushum - mahsulotlar tannarxi
    """
    orders = Order.objects.filter(created_at__date__gte=start, created_at__date__lte=end,
                                  is_paid=True, is_cancelled=False)
    items = OrderItem.objects.filter(order__in=orders)
    agg = items.aggregate(goods=Sum(F('price') * F('qty')), cogs=Sum(F('cost') * F('qty')), qty=Sum('qty'))
    goods, cogs = agg['goods'] or 0, agg['cogs'] or 0
    delivery = orders.aggregate(s=Sum('delivery_fee'))['s'] or 0
    revenue = goods + delivery
    gross = revenue - cogs
    other = Order.objects.filter(created_at__date__gte=start, created_at__date__lte=end)
    return {
        'orders': orders.count(), 'qty': agg['qty'] or 0,
        'goods': goods, 'delivery': delivery, 'revenue': revenue, 'cogs': cogs,
        'gross': gross,
        'gross_margin': round(gross * 100 / revenue, 1) if revenue else 0,
        'unpaid': other.filter(is_paid=False, is_cancelled=False).aggregate(s=Sum('total'))['s'] or 0,
        'cancelled': other.filter(is_cancelled=True).count(),
        'no_cost': items.filter(cost=0).count(),
    }


@admin_required
def finance_report(request):
    """Kun tanlanadi: o'sha kuni nima sotilgan, qancha tushum, qanchasi tannarx (xom ashyo), qanchasi foyda."""
    today = timezone.localdate()
    paid = Order.objects.filter(is_paid=True, is_cancelled=False)
    day = _parse_date(request.GET.get('date')) or today

    # Ro'yxat: sotuv bo'lgan kunlar (eng yangisi birinchi) + bugun
    days = list(paid.annotate(d=TruncDate('created_at')).values_list('d', flat=True).distinct().order_by('-d')[:90])
    if today not in days:
        days.insert(0, today)
    if day not in days:
        days.insert(0, day)
        days.sort(reverse=True)

    orders_qs = paid.filter(created_at__date=day)
    items = OrderItem.objects.filter(order__in=orders_qs)
    rows = list(items.values('name').annotate(q=Sum('qty'), rev=Sum(F('price') * F('qty')),
                                              cogs=Sum(F('cost') * F('qty'))).order_by('-q', 'name'))
    for r in rows:
        r['profit'] = r['rev'] - r['cogs']
    goods = sum(r['rev'] for r in rows)
    cogs = sum(r['cogs'] for r in rows)
    delivery = orders_qs.aggregate(s=Sum('delivery_fee'))['s'] or 0
    revenue = goods + delivery
    profit = revenue - cogs
    cogs_pct = round(cogs * 100 / revenue, 1) if revenue else 0
    return render(request, 'panel_admin/finance.html', {
        'day': day, 'days': days, 'rows': rows, 'qty': sum(r['q'] for r in rows),
        'orders': orders_qs.count(), 'goods': goods, 'delivery': delivery,
        'revenue': revenue, 'cogs': cogs, 'profit': profit,
        'cogs_pct': cogs_pct, 'profit_pct': round(100 - cogs_pct, 1) if revenue else 0,
        'no_cost': items.filter(cost=0).count(),
    })
