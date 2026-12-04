import re
from functools import wraps

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect

from .models import Employee

SESSION_KEY = 'employee_id'


def digits(s):
    return re.sub(r'\D', '', s or '')


def get_employee(request):
    """Telefon + parol bilan kirgan xodim (yoki None)."""
    if not hasattr(request, '_employee'):
        emp = None
        eid = request.session.get(SESSION_KEY)
        if eid:
            emp = Employee.objects.filter(pk=eid, is_frozen=False).first()  # muzlatilgan foydalanuvchi kira olmaydi
        request._employee = emp
    return request._employee


def current_role(request):
    """'admin' | 'seller' | None. Django superuser ham admin hisoblanadi."""
    u = request.user
    if u.is_authenticated and u.is_superuser:
        return 'admin'
    emp = get_employee(request)
    return emp.role if emp else None


def role_required(role):
    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            # Login vaqtincha o'chirilgan bo'lsa (settings.REQUIRE_LOGIN = False)
            if not getattr(settings, 'REQUIRE_LOGIN', True):
                return view(request, *args, **kwargs)
            r = current_role(request)
            if r is None:
                return redirect('login')
            if r != role:
                raise PermissionDenied
            return view(request, *args, **kwargs)
        return wrapper
    return decorator


admin_required = role_required('admin')
seller_required = role_required('seller')