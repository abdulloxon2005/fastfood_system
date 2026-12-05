from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme

from .models import Employee
from . import throttle
from .permissions import PWV_KEY, SESSION_KEY, current_role, digits, pw_version


def role_home(role):
    return 'panel_admin:index' if role == 'admin' else 'seller:index'


def home(request):
    role = current_role(request)
    if role is None:
        return redirect('login')
    return redirect(role_home(role))


def login_view(request):
    if current_role(request):
        return redirect(role_home(current_role(request)))
    error = ''
    if request.method == 'POST':
        phone = digits(request.POST.get('username'))
        password = request.POST.get('password', '')
        ks = throttle.keys(request, phone)
        wait = throttle.blocked_minutes(ks)
        if wait:
            return render(request, 'login.html', {'error': f"Juda ko'p xato urinish. {wait} daqiqadan keyin qayta urinib ko'ring."}, status=429)
        emp = None
        if phone:
            emp = next((e for e in Employee.objects.all() if digits(e.phone) == phone), None)
        if emp and emp.check_password(password):
            if emp.is_frozen:
                return render(request, 'login.html', {'error': "Hisobingiz muzlatilgan. Admin bilan bog'laning."})
            throttle.register_success(ks)
            request.session.cycle_key()
            request.session[SESSION_KEY] = emp.pk
            request.session[PWV_KEY] = pw_version(emp)
            return redirect(role_home(emp.role))
        throttle.register_failure(ks)
        wait = throttle.blocked_minutes(ks)
        error = (f"Juda ko'p xato urinish. {wait} daqiqadan keyin qayta urinib ko'ring."
                 if wait else "Telefon raqam yoki parol noto'g'ri.")
    return render(request, 'login.html', {'error': error})