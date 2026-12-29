"""Panel de administración del catálogo."""

from django.contrib import admin

from .forms import CodigoField, DuracionField
from .models import (
    Autor, Editorial, Ejemplar, Genero, Grabacion, Libro, Materia, Obra, Periodico,
    Productora, Revista,
)


@admin.register(Autor)
class AutorAdmin(admin.ModelAdmin):
    """Gestión de autores."""

    list_display = ['idAutor', 'nombre', 'apellidos']
    search_fields = ['nombre', 'apellidos']

    def has_delete_permission(self, request, obj=None):
        """Impide borrar a un autor con obras, que se quedarían sin él."""
        if obj and obj.obras.exists():
            return False
        return super().has_delete_permission(request, obj)


@admin.register(Editorial, Productora)
class EntidadAdmin(admin.ModelAdmin):
    """Gestión de editoriales y productoras."""

    list_display = ['identificador', 'nombre']
    search_fields = ['nombre']


class ObraBaseAdmin(admin.ModelAdmin):
    """Configuración común a todas las obras."""

    readonly_fields = ['tipo']
    autocomplete_fields = ['autor']

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        """Usa en los códigos y la duración los mismos campos que el resto de la web."""
        if db_field.name in ('isbn', 'issn', 'ean'):
            kwargs['form_class'] = CodigoField
        elif db_field.name == 'duracion':
            kwargs['form_class'] = DuracionField
        return super().formfield_for_dbfield(db_field, request, **kwargs)


@admin.register(Obra)
class ObraAdmin(ObraBaseAdmin):
    """Listado conjunto de obras. Se crean desde su tipo, para que tengan sus datos."""

    list_display = ['idObra', 'titulo', 'tipo', 'signatura', 'fechaPublicacion']
    list_filter = ['tipo']
    search_fields = ['titulo', 'signatura']

    def has_add_permission(self, request):
        """Impide crear una obra sin los datos de su tipo."""
        return False


@admin.register(Libro)
class LibroAdmin(ObraBaseAdmin):
    """Gestión de libros."""

    list_display = ['titulo', 'isbn', 'editorial', 'materia']
    list_filter = ['materia']
    list_select_related = ['editorial', 'materia__idSuper__idSuper']
    search_fields = ['titulo', 'isbn']
    autocomplete_fields = ['autor', 'editorial', 'materia']


@admin.register(Revista)
class RevistaAdmin(ObraBaseAdmin):
    """Gestión de revistas."""

    list_display = ['titulo', 'issn', 'volumen', 'numero', 'periodicidad', 'materia']
    list_filter = ['materia']
    list_select_related = ['materia__idSuper__idSuper']
    search_fields = ['titulo', 'issn']
    autocomplete_fields = ['autor', 'materia']


@admin.register(Periodico)
class PeriodicoAdmin(ObraBaseAdmin):
    """Gestión de periódicos."""

    list_display = ['titulo', 'issn', 'numero', 'edicion', 'director']
    search_fields = ['titulo', 'issn']


@admin.register(Grabacion)
class GrabacionAdmin(ObraBaseAdmin):
    """Gestión de grabaciones."""

    list_display = ['titulo', 'ean', 'soporte', 'genero']
    list_filter = ['soporte', 'genero']
    list_select_related = ['genero__idSuper__idSuper']
    search_fields = ['titulo', 'ean']
    autocomplete_fields = ['autor', 'productora', 'genero']


@admin.register(Ejemplar)
class EjemplarAdmin(admin.ModelAdmin):
    """Gestión de ejemplares."""

    list_display = ['idEjemplar', 'obra', 'estado']
    list_select_related = ['obra']
    search_fields = ['obra__titulo']
    autocomplete_fields = ['obra']

    def get_queryset(self, request):
        """Carga los préstamos junto con los ejemplares para calcular su estado."""
        return super().get_queryset(request).prefetch_related('prestamos')

    def has_delete_permission(self, request, obj=None):
        """
        Impide borrar un ejemplar prestado.

        Django consulta este permiso también al borrar su obra.
        """
        if obj and obj.prestamo_activo:
            return False
        return super().has_delete_permission(request, obj)


@admin.register(Materia, Genero)
class CategoriaAdmin(admin.ModelAdmin):
    """Gestión de materias y géneros. Se muestran con su ruta completa."""

    list_display = ['id', '__str__', 'idSuper']
    list_filter = ['idSuper']
    list_select_related = ['idSuper__idSuper']
    search_fields = ['nombre']
    autocomplete_fields = ['idSuper']
