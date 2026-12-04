from .permissions import current_role, get_employee


def me(request):
    emp = get_employee(request)
    u = request.user
    if emp:
        name = f'{emp.first_name} {emp.last_name}'
    elif u.is_authenticated:
        name = u.get_full_name() or u.username
    else:
        name = ''
    ctx = {'me_name': name, 'me_role': current_role(request)}
    if u.is_authenticated and u.is_superuser:
        from .models import PasswordChange
        ctx['pw_notice_count'] = PasswordChange.objects.count()
    return ctx