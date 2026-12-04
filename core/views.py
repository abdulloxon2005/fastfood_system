from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme

from .models import Employee
from .permissions import SESSION_KEY, current_role, digits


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
        emp = None
        if phone:
            emp = next((e for e in Employee.objects.all() if digits(e.phone) == phone), None)
        if emp and emp.check_password(password):
            if emp.is_frozen:
                return render(request, 'login.html', {'error': "Hisobingiz muzlatilgan. Admin bilan bog'laning."})
            request.session.cycle_key()
            request.session[SESSION_KEY] = emp.pk
            return redirect(role_home(emp.role))
        error = "Telefon raqam yoki parol noto'g'ri."
    return render(request, 'login.html', {'error': error})