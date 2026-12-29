"""
Vistas de préstamos.

Las reglas están en :class:`~prestamos.models.Prestamo`; aquí solo se comprueban los
permisos y se muestra el resultado. Prestar y devolver queda reservado al personal, y
prorrogar puede hacerlo también el socio con sus propios préstamos.
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme

from catalogo.models import Ejemplar
from gestionUsuarios.decorators import bibliotecario_required
from gestionUsuarios.models import Usuario
from liber.busqueda import coincide

from .forms import PrestarForm, texto_socio
from .models import Prestamo


def _url_vuelta(request, prestamo):
    """
    Página a la que volver tras devolver o prorrogar.

    Es la indicada en el parámetro ``next``, siempre que sea de esta web, o la ficha
    de la obra.
    """
    url = request.POST.get('next') or request.GET.get('next')
    if url_has_allowed_host_and_scheme(url, allowed_hosts={request.get_host()}):
        return url
    return reverse('catalogo:detalle_obra', args=[prestamo.ejemplar.obra_id])


@bibliotecario_required
def lista_prestamos(request):
    """
    Lista los préstamos activos, primero los que antes vencen.

    El parámetro ``busqueda`` filtra por socio, obra, signatura, número de socio o
    número de ejemplar, y ``vencidos`` deja solo los que están fuera de plazo.
    """
    prestamos = Prestamo.objects.filter(fechaDevolucion__isnull=True)
    total_vencidos = prestamos.filter(fechaFin__lt=timezone.localdate()).count()

    solo_vencidos = 'vencidos' in request.GET
    if solo_vencidos:
        prestamos = prestamos.filter(fechaFin__lt=timezone.localdate())

    busqueda = request.GET.get('busqueda', '').strip()
    if busqueda:
        condicion = coincide(
            busqueda,
            'socio__usuario__first_name', 'socio__usuario__last_name',
            'socio__usuario__username', 'ejemplar__obra__titulo', 'ejemplar__obra__signatura',
        )
        if busqueda.isdecimal():
            condicion |= Q(socio__numSocio=busqueda) | Q(ejemplar=busqueda)
        prestamos = prestamos.filter(condicion)

    # Los préstamos del socio hacen falta para saber si está penalizado
    prestamos = prestamos.select_related(
        'socio__usuario', 'ejemplar__obra'
    ).prefetch_related('socio__prestamos').order_by('fechaFin', 'pk')

    return render(request, 'lista_prestamos.html', {
        'page_obj': Paginator(prestamos, 20).get_page(request.GET.get('page')),
        'busqueda': busqueda,
        'solo_vencidos': solo_vencidos,
        'total_vencidos': total_vencidos,
    })


@bibliotecario_required
def prestar_ejemplar(request, pk):
    """Presta un ejemplar al socio elegido en el formulario."""
    ejemplar = get_object_or_404(Ejemplar.objects.select_related('obra'), pk=pk)
    ficha = redirect('catalogo:detalle_obra', pk=ejemplar.obra_id)

    puede, motivo = ejemplar.obra.puede_prestarse()
    if puede and ejemplar.prestamo_activo:
        puede, motivo = False, f'El ejemplar #{pk} ya está prestado.'
    if not puede:
        messages.error(request, motivo)
        return ficha

    form = PrestarForm(request.POST or None)
    if form.is_valid():
        try:
            prestamo = Prestamo.prestar(ejemplar, form.cleaned_data['socio'])
        except ValidationError as error:
            messages.error(request, error.message)
        else:
            messages.success(
                request,
                f'Préstamo registrado: ejemplar #{pk} de "{ejemplar.obra.titulo}" a '
                f'{prestamo.socio.nombre}, hasta el {prestamo.fechaFin:%d/%m/%Y}.'
            )
            return ficha

    return render(request, 'prestar_ejemplar.html', {'ejemplar': ejemplar, 'form': form})


@bibliotecario_required
def devolver_ejemplar(request, pk):
    """Registra la devolución de un préstamo activo, previa confirmación."""
    prestamo = get_object_or_404(Prestamo, pk=pk)
    vuelta = _url_vuelta(request, prestamo)

    if request.method == 'POST' or prestamo.fechaDevolucion:
        try:
            prestamo.devolver()
        except ValidationError as error:
            messages.error(request, error.message)
        else:
            messages.success(
                request, f'Ejemplar #{prestamo.ejemplar_id} devuelto correctamente.'
            )
        return redirect(vuelta)

    return render(request, 'devolver_ejemplar.html', {'prestamo': prestamo, 'vuelta': vuelta})


@login_required
def prorrogar_prestamo(request, pk):
    """
    Prorroga un préstamo, previa confirmación.

    Un socio solo puede prorrogar los suyos; el personal, los de cualquiera.
    """
    prestamo = get_object_or_404(Prestamo, pk=pk)
    if (request.user.tipo == Usuario.TipoUsuario.SOCIO
            and prestamo.socio.usuario != request.user):
        raise PermissionDenied
    vuelta = _url_vuelta(request, prestamo)

    puede, motivo = prestamo.puede_prorrogarse()
    if not puede:
        messages.error(request, motivo)
        return redirect(vuelta)

    if request.method == 'POST':
        try:
            prestamo.prorrogar()
        except ValidationError as error:
            messages.error(request, error.message)
        else:
            messages.success(
                request,
                f'Prórroga aplicada. Nueva fecha de devolución: {prestamo.fechaFin:%d/%m/%Y}. '
                f'Prórrogas restantes: {prestamo.prorrogasRestantes}.'
            )
        return redirect(vuelta)

    return render(request, 'prorrogar_prestamo.html', {'prestamo': prestamo, 'vuelta': vuelta})


@bibliotecario_required
def buscar_socios(request):
    """
    Busca socios con la cuenta activa para el autocompletado.

    Admite nombre, apellidos o correo a partir de 2 caracteres, o el número de socio.
    Responde en JSON con ``id`` y ``texto`` de hasta 10 socios.
    """
    texto = request.GET.get('q', '').strip()
    socios = PrestarForm.base_fields['socio'].queryset.order_by(
        'usuario__last_name', 'usuario__first_name'
    )
    if texto.isdecimal():
        socios = socios.filter(numSocio=texto)
    elif len(texto) >= 2:
        socios = socios.filter(coincide(
            texto, 'usuario__first_name', 'usuario__last_name', 'usuario__email'
        ))
    else:
        socios = socios.none()

    return JsonResponse({
        'socios': [{'id': socio.pk, 'texto': texto_socio(socio)} for socio in socios[:10]]
    })
