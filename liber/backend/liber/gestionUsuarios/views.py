"""
Vistas de usuarios.

El inicio y cierre de sesión y la gestión de contraseñas no están aquí: usan las
vistas de Django, configuradas en :mod:`gestionUsuarios.urls`.
"""

from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .decorators import admin_required, bibliotecario_required, socio_required, solo_invitados
from .forms import (
    ConfiguracionBibliotecarioForm,
    ConfiguracionCuentaForm,
    RegistroBibliotecarioForm,
    RegistroSocioForm,
    UsuarioEditForm,
)
from .models import Usuario


def _procesar_registro_socio(request, template_name, on_success):
    """
    Lógica común del registro público y del alta por el personal.

    Args:
        request (HttpRequest): Petición recibida.
        template_name (str): Plantilla del formulario.
        on_success (Callable): Recibe el usuario creado y devuelve la respuesta.

    Returns:
        HttpResponse: Respuesta de ``on_success`` o el formulario.
    """
    if request.method == 'POST':
        form = RegistroSocioForm(request.POST)
        if form.is_valid():
            return on_success(form.save())
        messages.error(request, 'Por favor corrige los errores del formulario.')
    else:
        form = RegistroSocioForm()

    return render(request, template_name, {'form': form})


def _usuarios_visibles(usuario):
    """
    Usuarios que puede consultar otro usuario del personal.

    El administrador los ve a todos; el bibliotecario, a todos menos a los
    administradores.
    """
    if usuario.tipo == Usuario.TipoUsuario.ADMIN:
        return Usuario.objects.all()
    return Usuario.objects.exclude(Q(tipo=Usuario.TipoUsuario.ADMIN) | Q(is_superuser=True))


def _puede_gestionar(gestor, usuario):
    """Indica si ``gestor`` puede editar o eliminar a ``usuario``."""
    return gestor.tipo == Usuario.TipoUsuario.ADMIN or usuario.tipo == Usuario.TipoUsuario.SOCIO


def _prestamos_activos(socio):
    """Préstamos sin devolver de un socio, primero los que antes vencen."""
    return socio.prestamos.filter(
        fechaDevolucion__isnull=True,
    ).select_related('ejemplar__obra').order_by('fechaFin')


@solo_invitados
def registro_view(request):
    """Registro público: crea la cuenta de socio e inicia su sesión."""

    def on_success(usuario):
        login(request, usuario)
        messages.success(request, '¡Bienvenido a Liber!')
        return redirect('home')

    return _procesar_registro_socio(request, 'registro.html', on_success)


@bibliotecario_required
def alta_socio_view(request):
    """Alta de un socio por un bibliotecario o un administrador."""

    def on_success(usuario):
        messages.success(request, f'Socio {usuario.get_full_name()} creado correctamente.')
        return redirect('gestionUsuarios:lista_usuarios')

    return _procesar_registro_socio(request, 'alta_socio.html', on_success)


@admin_required
def crear_bibliotecario_view(request):
    """Alta de un bibliotecario por un administrador."""
    if request.method == 'POST':
        form = RegistroBibliotecarioForm(request.POST)
        if form.is_valid():
            usuario = form.save()
            messages.success(request, f'Bibliotecario {usuario.username} creado.')
            return redirect('gestionUsuarios:lista_usuarios')
    else:
        form = RegistroBibliotecarioForm()
    return render(request, 'crear_bibliotecario.html', {'form': form})


@login_required
def perfil_view(request):
    """Perfil del usuario y, si es socio, sus préstamos activos."""
    prestamos_activos = []
    socio_penalizado = False
    if hasattr(request.user, 'socio_profile'):
        socio = request.user.socio_profile
        prestamos_activos = _prestamos_activos(socio)
        socio_penalizado = socio.esta_penalizado

    # La columna de acciones solo aparece si puede prorrogar algún préstamo
    hay_acciones = not socio_penalizado and any(
        not p.esta_vencido and p.prorrogasRestantes > 0 for p in prestamos_activos
    )
    return render(request, 'perfil.html', {
        'prestamos_activos': prestamos_activos,
        'socio_penalizado': socio_penalizado,
        'hay_acciones': hay_acciones,
    })


@bibliotecario_required
def lista_usuarios(request):
    """
    Lista paginada de usuarios.

    El parámetro ``busqueda`` filtra por usuario, nombre, apellidos o correo, sin
    distinguir mayúsculas ni tildes.
    """
    usuarios = _usuarios_visibles(request.user).order_by('username')
    total_usuarios = usuarios.count()

    busqueda = request.GET.get('busqueda', '').strip()
    if busqueda:
        usuarios = usuarios.filter(
            Q(username__unaccent__icontains=busqueda) |
            Q(first_name__unaccent__icontains=busqueda) |
            Q(last_name__unaccent__icontains=busqueda) |
            Q(email__unaccent__icontains=busqueda)
        )

    return render(request, 'lista_usuarios.html', {
        'page_obj': Paginator(usuarios, 10).get_page(request.GET.get('page')),
        'busqueda': busqueda,
        'total_usuarios': total_usuarios,
        'titulo': 'Gestión de Usuarios',
    })


@bibliotecario_required
def detalle_usuario(request, pk):
    """
    Ficha de un usuario, con los datos de su perfil.

    Args:
        request (HttpRequest): Petición recibida.
        pk (int): Identificador del usuario.
    """
    usuario = get_object_or_404(_usuarios_visibles(request.user), pk=pk)

    perfil = None
    prestamos_activos = []
    socio_penalizado = False
    if usuario.tipo == Usuario.TipoUsuario.SOCIO:
        perfil = getattr(usuario, 'socio_profile', None)
        if perfil:
            prestamos_activos = _prestamos_activos(perfil)
            socio_penalizado = perfil.esta_penalizado
    elif usuario.tipo == Usuario.TipoUsuario.BIBLIOTECARIO:
        perfil = getattr(usuario, 'bibliotecario_profile', None)

    return render(request, 'detalle_usuario.html', {
        'usuario': usuario,
        'perfil': perfil,
        'prestamos_activos': prestamos_activos,
        'hoy': timezone.localdate(),
        'socio_penalizado': socio_penalizado,
    })


@bibliotecario_required
def editar_usuario(request, pk):
    """
    Edición de los datos de un usuario.

    El bibliotecario solo puede editar socios. Nadie puede desactivar aquí su
    propia cuenta.

    Args:
        request (HttpRequest): Petición recibida.
        pk (int): Identificador del usuario.
    """
    usuario = get_object_or_404(_usuarios_visibles(request.user), pk=pk)
    if not _puede_gestionar(request.user, usuario):
        messages.error(request, 'Los bibliotecarios solo pueden editar socios.')
        return redirect('gestionUsuarios:lista_usuarios')

    form = UsuarioEditForm(request.POST or None, instance=usuario)
    form.fields['is_active'].disabled = usuario == request.user

    if request.method == 'POST':
        if form.is_valid():
            form.save()
            messages.success(request, f'Usuario {usuario.username} actualizado correctamente.')
            return redirect('gestionUsuarios:detalle_usuario', pk=usuario.pk)
        messages.error(request, 'Por favor corrige los errores del formulario.')

    return render(request, 'editar_usuario.html', {'form': form, 'usuario': usuario})


@bibliotecario_required
def eliminar_usuario(request, pk):
    """
    Eliminación de un usuario, previa confirmación.

    El bibliotecario solo puede eliminar socios y nadie puede eliminarse a sí
    mismo. Un socio debe cumplir además
    :meth:`~gestionUsuarios.models.Socio.puede_darse_de_baja`.

    Args:
        request (HttpRequest): Petición recibida.
        pk (int): Identificador del usuario.
    """
    usuario = get_object_or_404(_usuarios_visibles(request.user), pk=pk)
    if not _puede_gestionar(request.user, usuario):
        messages.error(request, 'Los bibliotecarios solo pueden eliminar socios.')
        return redirect('gestionUsuarios:lista_usuarios')

    if usuario == request.user:
        messages.error(request, 'No puedes eliminarte a ti mismo.')
        return redirect('gestionUsuarios:lista_usuarios')

    if hasattr(usuario, 'socio_profile'):
        puede, motivo = usuario.socio_profile.puede_darse_de_baja()
        if not puede:
            messages.error(request, motivo)
            return redirect('gestionUsuarios:detalle_usuario', pk=usuario.pk)

    if request.method == 'POST':
        nombre = usuario.get_full_name() or usuario.username
        usuario.delete()
        messages.success(request, f'Usuario {nombre} eliminado correctamente.')
        return redirect('gestionUsuarios:lista_usuarios')

    return render(request, 'eliminar_usuario.html', {
        'usuario': usuario,
        'titulo': 'Confirmar eliminación',
    })


@socio_required
def baja_cuenta(request):
    """
    Baja del propio socio: elimina su cuenta y cierra la sesión.

    Solo se admite por POST y si cumple
    :meth:`~gestionUsuarios.models.Socio.puede_darse_de_baja`.
    """
    if request.method != 'POST':
        return redirect('gestionUsuarios:configuracion_cuenta')

    usuario = request.user
    if hasattr(usuario, 'socio_profile'):
        puede, motivo = usuario.socio_profile.puede_darse_de_baja()
        if not puede:
            messages.error(request, motivo)
            return redirect('gestionUsuarios:configuracion_cuenta')

    logout(request)
    usuario.delete()
    messages.success(request, 'Tu cuenta se ha eliminado correctamente.')
    return redirect('home')


@login_required
def configuracion_cuenta(request):
    """
    Edición de los datos personales de cualquier usuario.

    El bibliotecario puede cambiar además su turno. Los datos que asigna el
    sistema se muestran como solo lectura.
    """
    usuario = request.user
    es_bibliotecario = (
        usuario.tipo == Usuario.TipoUsuario.BIBLIOTECARIO
        and hasattr(usuario, 'bibliotecario_profile')
    )
    es_socio = (
        usuario.tipo == Usuario.TipoUsuario.SOCIO
        and hasattr(usuario, 'socio_profile')
    )

    datos = request.POST or None
    form = ConfiguracionCuentaForm(datos, instance=usuario)
    form_bibliotecario = None
    if es_bibliotecario:
        form_bibliotecario = ConfiguracionBibliotecarioForm(
            datos, instance=usuario.bibliotecario_profile
        )

    if request.method == 'POST':
        formularios = [f for f in (form, form_bibliotecario) if f is not None]
        # lista y no generador: así se validan todos y se muestran todos los errores
        if all([f.is_valid() for f in formularios]):
            for formulario in formularios:
                formulario.save()
            messages.success(request, 'Tus datos se han actualizado correctamente.')
            return redirect('gestionUsuarios:configuracion_cuenta')
        messages.error(request, 'Por favor corrige los errores del formulario.')

    # Datos de solo lectura según el tipo
    datos_solo_lectura = {}
    if es_socio:
        socio = usuario.socio_profile
        penalizado = socio.esta_penalizado  # actualiza también la fecha
        datos_solo_lectura = {
            'Número de socio': socio.numSocio,
            'Penalizado': 'Sí' if penalizado else 'No',
            'Fecha de penalización': (
                socio.fechaPenalizacion.strftime('%d/%m/%Y') if socio.fechaPenalizacion else '—'
            ),
        }
    elif es_bibliotecario:
        datos_solo_lectura = {'Número de empleado': usuario.bibliotecario_profile.numEmpleado}

    return render(request, 'configuracion_cuenta.html', {
        'form': form,
        'form_bibliotecario': form_bibliotecario,
        'es_bibliotecario': es_bibliotecario,
        'es_socio': es_socio,
        'es_admin': usuario.tipo == Usuario.TipoUsuario.ADMIN,
        'datos_solo_lectura': datos_solo_lectura,
    })
