"""Login brute-force himoyasi: 10 ta xato urinishdan keyin 5 daqiqaga blok.

Hisob bazada saqlanadi (gunicorn'ning bir nechta worker'i orasida to'g'ri ishlashi uchun).
Ikki kalit bo'yicha: telefon raqam va IP manzil — istalgani bloklansa, kirish yopiladi.
"""
import datetime

from django.db import transaction
from django.utils import timezone

from .models import LoginAttempt

MAX_FAILS = 10
BLOCK_MINUTES = 5
RESET_AFTER = datetime.timedelta(minutes=30)  # shundan keyin eski xatolar hisobdan chiqadi


def client_ip(request):
    # nginx X-Forwarded-For ga haqiqiy IP ni OXIRIDA qo'shadi (mijoz yuborgan qiymatlarga ishonib bo'lmaydi)
    xff = request.META.get('HTTP_X_FORWARDED_FOR', '')
    if xff:
        return xff.split(',')[-1].strip()[:45]
    return (request.META.get('REMOTE_ADDR') or '')[:45]


def keys(request, phone_digits):
    ks = ['ip:' + client_ip(request)]
    if phone_digits:
        ks.append('ph:' + phone_digits[:20])
    return ks


def blocked_minutes(ks):
    """Blok bo'lsa, qolgan daqiqalar (butun, kamida 1); aks holda 0."""
    now = timezone.now()
    left = 0
    for a in LoginAttempt.objects.filter(key__in=ks, blocked_until__gt=now):
        left = max(left, int((a.blocked_until - now).total_seconds() // 60) + 1)
    return left


def register_failure(ks):
    now = timezone.now()
    with transaction.atomic():
        for k in ks:
            a, _ = LoginAttempt.objects.select_for_update().get_or_create(key=k)
            if now - a.last_fail > RESET_AFTER:
                a.fails = 0
            a.fails += 1
            a.last_fail = now
            if a.fails >= MAX_FAILS:
                a.blocked_until = now + datetime.timedelta(minutes=BLOCK_MINUTES)
                a.fails = 0
            a.save()


def register_success(ks):
    # faqat telefon hisobi tozalanadi; IP hisobi saqlanadi (o'z akkaunti bilan kirib hisobni nollab bo'lmasin)
    LoginAttempt.objects.filter(key__in=[k for k in ks if k.startswith('ph:')]).delete()
