"""
Vistas del catálogo.

La consulta es pública. Registrar y editar obras, y añadir o dar de baja ejemplares,
queda reservado a bibliotecarios y administradores. Las vistas ``buscar_*`` y
``crear_*`` responden en JSON a los buscadores del formulario de obras.
"""

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from gestionUsuarios.decorators import bibliotecario_required

from .forms import GrabacionForm, LibroForm, PeriodicoForm, RevistaForm
from .models import Autor, Editorial, Ejemplar, Genero, Materia, Obra, Productora

#: Formulario que corresponde a cada valor de ``Obra.tipo``.
FORMULARIOS_POR_TIPO = {
    'LIBRO': LibroForm,
    'REVISTA': RevistaForm,
    'PERIODICO': PeriodicoForm,
    'GRABACION': GrabacionForm,
}


def _coincide(texto, *campos):
    """
    Construye una búsqueda por palabras, sin distinguir mayúsculas ni tildes.

    Cada palabra debe aparecer en alguno de los campos. Así, «Gabriel García»
    encuentra al autor aunque el nombre y los apellidos se guarden por separado.

    Args:
        texto (str): Texto escrito por el usuario.
        *campos (str): Campos en los que buscar.

    Returns:
        Q: Condición para ``filter()``.
    """
    condicion = Q()
    for palabra in texto.split():
        en_algun_campo = Q()
        for campo in campos:
            en_algun_campo |= Q(**{f'{campo}__unaccent__icontains': palabra})
        condicion &= en_algun_campo
    return condicion


def _categoria_elegida(request, modelo, parametro):
    """Devuelve la materia o el género indicado en la URL, o ``None``."""
    pk = request.GET.get(parametro, '')
    return modelo.objects.filter(pk=pk).first() if pk.isdecimal() else None


# --- Consulta pública ---

def catalogo_home(request):
    """Portada del catálogo, con las cifras y las últimas incorporaciones."""
    context = {
        'total_obras': Obra.objects.count(),
        'total_autores': Autor.objects.count(),
        'total_ejemplares': Ejemplar.objects.count(),
        'ultimas_obras': Obra.objects.prefetch_related('autor').order_by('-idObra')[:5],
        'autores_destacados': Autor.objects.annotate(
            num_obras=Count('obras')
        ).filter(num_obras__gt=0).order_by('-num_obras')[:5],
    }
    return render(request, 'catalogo_home.html', context)


def lista_obras(request):
    """
    Lista las obras, con búsqueda y filtros.

    Busca por título, autor, signatura o código (ISBN, ISSN o EAN, con o sin guiones).
    Al filtrar por una materia o un género se incluyen los que dependen de él.
    """
    obras = Obra.objects.select_related(
        'libro__materia__idSuper__idSuper',
        'revista__materia__idSuper__idSuper',
        'grabacion__genero__idSuper__idSuper',
    ).prefetch_related('autor').order_by('titulo', 'idObra')

    busqueda = request.GET.get('busqueda', '').strip()
    if busqueda:
        codigo = busqueda.replace('-', '').replace(' ', '')
        obras = obras.filter(
            _coincide(busqueda, 'titulo', 'autor__nombre', 'autor__apellidos', 'signatura')
            | Q(libro__isbn__iexact=codigo)
            | Q(revista__issn__iexact=codigo)
            | Q(periodico__issn__iexact=codigo)
            | Q(grabacion__ean=codigo)
        ).distinct()

    tipo = request.GET.get('tipo', '')
    if tipo:
        obras = obras.filter(tipo=tipo)

    materia = _categoria_elegida(request, Materia, 'materia')
    if materia:
        ids = materia.ids_con_descendientes()
        obras = obras.filter(Q(libro__materia__in=ids) | Q(revista__materia__in=ids))

    genero = _categoria_elegida(request, Genero, 'genero')
    if genero:
        obras = obras.filter(grabacion__genero__in=genero.ids_con_descendientes())

    context = {
        'page_obj': Paginator(obras, 12).get_page(request.GET.get('page')),
        'busqueda': busqueda,
        'tipo': tipo,
        'materia': materia,
        'genero': genero,
        'tipos': Obra.TIPO_OBRA,
        'materias': Materia.objects.select_related('idSuper__idSuper'),
        'generos': Genero.objects.select_related('idSuper__idSuper'),
    }
    return render(request, 'lista_obras.html', context)


def detalle_obra(request, pk):
    """Ficha de una obra con sus datos específicos y sus ejemplares."""
    obra = get_object_or_404(Obra, pk=pk)
    modelo = FORMULARIOS_POR_TIPO[obra.tipo]._meta.model

    context = {
        'obra': obra,
        'datos_especificos': modelo.objects.filter(pk=pk).first(),
        'ejemplares': obra.ejemplares.prefetch_related('prestamos').order_by('idEjemplar'),
        'autores': obra.autor.all(),
        'puede_prestarse': obra.puede_prestarse()[0],
    }
    return render(request, 'detalle_obra.html', context)


def lista_autores(request):
    """Lista los autores, con búsqueda por nombre y apellidos."""
    autores = Autor.objects.annotate(
        num_obras=Count('obras')
    ).order_by('apellidos', 'nombre', 'idAutor')

    busqueda = request.GET.get('busqueda', '').strip()
    if busqueda:
        autores = autores.filter(_coincide(busqueda, 'nombre', 'apellidos'))

    context = {
        'page_obj': Paginator(autores, 20).get_page(request.GET.get('page')),
        'busqueda': busqueda,
    }
    return render(request, 'lista_autores.html', context)


def detalle_autor(request, pk):
    """Ficha de un autor con sus obras."""
    autor = get_object_or_404(Autor, pk=pk)
    return render(request, 'detalle_autor.html', {
        'autor': autor,
        'obras': autor.obras.order_by('titulo'),
    })


# --- Gestión de obras y ejemplares ---

@bibliotecario_required
def registrar_ejemplar(request):
    """
    Registra una obra nueva junto con su primer ejemplar.

    Sin el parámetro ``tipo`` en la URL muestra las clases de obra disponibles; con
    él, el formulario correspondiente.
    """
    tipo = request.GET.get('tipo', '')
    if not tipo:
        return render(request, 'seleccionar_tipo_ejemplar.html', {'tipos': Obra.TIPO_OBRA})

    if tipo not in FORMULARIOS_POR_TIPO:
        messages.error(request, 'Tipo de ejemplar no válido.')
        return redirect('catalogo:registrar_ejemplar')

    form = FORMULARIOS_POR_TIPO[tipo](request.POST or None)
    if request.method == 'POST':
        if form.is_valid():
            with transaction.atomic():
                obra = form.save()
                Ejemplar.objects.create(obra=obra)
            messages.success(
                request, f'{obra.get_tipo_display()} "{obra.titulo}" registrado correctamente.'
            )
            return redirect('catalogo:detalle_obra', pk=obra.pk)
        messages.error(request, 'Por favor corrige los errores del formulario.')

    return render(request, 'formulario_obra.html', {
        'form': form,
        'tipo_display': dict(Obra.TIPO_OBRA)[tipo],
    })


@bibliotecario_required
def editar_obra(request, pk):
    """Edita los datos de una obra. Su tipo no puede cambiarse."""
    tipo = get_object_or_404(Obra, pk=pk).tipo
    FormClass = FORMULARIOS_POR_TIPO[tipo]
    obra = get_object_or_404(FormClass._meta.model, pk=pk)

    form = FormClass(request.POST or None, instance=obra)
    if request.method == 'POST':
        if form.is_valid():
            with transaction.atomic():
                form.save()
            messages.success(request, 'Los cambios se han guardado correctamente.')
            return redirect('catalogo:detalle_obra', pk=pk)
        messages.error(request, 'Por favor corrige los errores del formulario.')

    return render(request, 'formulario_obra.html', {
        'form': form,
        'obra_pk': pk,
        'tipo_display': dict(Obra.TIPO_OBRA)[tipo],
    })


@bibliotecario_required
@require_POST
def agregar_ejemplar(request, pk):
    """Añade un ejemplar a una obra ya registrada."""
    obra = get_object_or_404(Obra, pk=pk)
    Ejemplar.objects.create(obra=obra)
    messages.success(request, f'Se ha añadido un nuevo ejemplar a "{obra.titulo}".')
    return redirect('catalogo:detalle_obra', pk=pk)


@bibliotecario_required
@require_POST
def baja_ejemplar(request, pk):
    """Elimina un ejemplar, por ejemplo por pérdida o deterioro, si no está prestado."""
    ejemplar = get_object_or_404(Ejemplar, pk=pk)
    if ejemplar.prestamo_activo:
        messages.error(request, 'No se puede dar de baja un ejemplar prestado.')
    else:
        messages.success(request, f'Ejemplar #{ejemplar.pk} dado de baja.')
        ejemplar.delete()
    return redirect('catalogo:detalle_obra', pk=ejemplar.obra_id)


# --- API de los buscadores del formulario ---

def _buscar(request, clave, modelo, *campos):
    """
    Busca entidades por texto para el autocompletado.

    Args:
        request (HttpRequest): Petición con el texto en el parámetro ``q``.
        clave (str): Clave de la respuesta JSON que contiene los resultados.
        modelo (type[Model]): Modelo en el que buscar.
        *campos (str): Campos en los que buscar y por los que ordenar.

    Returns:
        JsonResponse: Hasta 10 resultados con ``id`` y ``texto``. Ninguno si el texto
        tiene menos de 2 caracteres.
    """
    texto = request.GET.get('q', '').strip()
    encontrados = []
    if len(texto) >= 2:
        encontrados = modelo.objects.filter(_coincide(texto, *campos)).order_by(*campos)[:10]
    return JsonResponse({clave: [{'id': e.pk, 'texto': str(e)} for e in encontrados]})


def _crear(request, modelo, *campos):
    """
    Crea una entidad con los datos del formulario emergente.

    Si ya existe una igual, sin distinguir mayúsculas, la reutiliza para no
    duplicarla.

    Args:
        request (HttpRequest): Petición POST con los datos.
        modelo (type[Model]): Modelo que se va a crear.
        *campos (str): Campos que se leen de la petición.

    Returns:
        JsonResponse: ``id`` y ``texto`` de la entidad, o ``error`` con código 400 si
        los datos no son válidos.
    """
    datos = {campo: request.POST.get(campo, '').strip() or None for campo in campos}
    if not datos['nombre']:
        return JsonResponse({'error': 'El nombre es obligatorio.'}, status=400)

    entidad = modelo.objects.filter(
        **{f'{campo}__iexact': valor for campo, valor in datos.items()}
    ).first()
    if entidad is None:
        entidad = modelo(**datos)
        try:
            entidad.full_clean()
        except ValidationError as error:
            return JsonResponse({'error': ' '.join(error.messages)}, status=400)
        entidad.save()
    return JsonResponse({'id': entidad.pk, 'texto': str(entidad)})


@bibliotecario_required
def buscar_autores(request):
    """Busca autores por nombre y apellidos."""
    return _buscar(request, 'autores', Autor, 'nombre', 'apellidos')


@bibliotecario_required
def buscar_editoriales(request):
    """Busca editoriales por nombre."""
    return _buscar(request, 'editoriales', Editorial, 'nombre')


@bibliotecario_required
def buscar_productoras(request):
    """Busca productoras por nombre."""
    return _buscar(request, 'productoras', Productora, 'nombre')


@bibliotecario_required
@require_POST
def crear_autor(request):
    """Crea un autor. Los apellidos son opcionales."""
    return _crear(request, Autor, 'nombre', 'apellidos')


@bibliotecario_required
@require_POST
def crear_editorial(request):
    """Crea una editorial."""
    return _crear(request, Editorial, 'nombre')


@bibliotecario_required
@require_POST
def crear_productora(request):
    """Crea una productora."""
    return _crear(request, Productora, 'nombre')
