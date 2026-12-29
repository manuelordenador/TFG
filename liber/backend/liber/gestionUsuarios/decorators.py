"""
Decoradores que limitan el acceso a las vistas según el tipo de usuario.

``admin_required``, ``bibliotecario_required`` y ``socio_required`` son atajos de
:func:`roles_required`. ``bibliotecario_required`` admite también a los
administradores, que pueden hacer todo lo que hace un bibliotecario.
"""

from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect


def roles_required(*tipos_permitidos):
    """
    Permite el acceso solo a los usuarios de los tipos indicados.

    Sin sesión iniciada redirige al inicio de sesión, por lo que no hace falta
    añadir ``login_required``. Con otro tipo de usuario responde con un error 403.

    Args:
        *tipos_permitidos (str): Valores admitidos de ``Usuario.tipo``.

    Returns:
        Callable: Decorador para la vista.

    Example:
        ::

            @roles_required('BIBLIOTECARIO', 'ADMIN')
            def mi_vista(request):
                ...
    """
    def decorator(view_func):
        @login_required
        @wraps(view_func)
        def wrapper(request, *args, **kwargs):
            if request.user.tipo not in tipos_permitidos:
                raise PermissionDenied
            return view_func(request, *args, **kwargs)
        return wrapper
    return decorator


admin_required = roles_required('ADMIN')
bibliotecario_required = roles_required('BIBLIOTECARIO', 'ADMIN')
socio_required = roles_required('SOCIO')


def solo_invitados(view_func):
    """
    Permite el acceso solo a quien no ha iniciado sesión.

    A los demás los redirige a la página de inicio.
    """
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect('home')
        return view_func(request, *args, **kwargs)
    return wrapper
