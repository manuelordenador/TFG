"""Panel de administración de préstamos."""

from django.contrib import admin

from .models import Prestamo


@admin.register(Prestamo)
class PrestamoAdmin(admin.ModelAdmin):
    """
    Consulta y corrección de préstamos.

    Al crear uno se aplican las mismas reglas que en la web. Las devoluciones se
    registran solo desde la web, para que se aplique la penalización si procede.
    """

    list_display = [
        'id', 'socio_display', 'ejemplar_display', 'fechaInicio', 'fechaFin',
        'fechaDevolucion', 'estado_prestamo', 'prorrogasRestantes',
    ]
    list_filter = ['fechaInicio', 'fechaFin', 'fechaDevolucion', 'prorrogasRestantes']
    list_select_related = ['socio__usuario', 'ejemplar__obra']
    list_per_page = 25
    search_fields = [
        'socio__usuario__username',
        'socio__usuario__first_name',
        'socio__usuario__last_name',
        'socio__usuario__email',
        'socio__numSocio',
        'ejemplar__obra__titulo',
        'ejemplar__obra__signatura',
    ]
    ordering = ['-fechaInicio']
    date_hierarchy = 'fechaInicio'
    autocomplete_fields = ['socio', 'ejemplar']
    fieldsets = (
        ('Información del préstamo', {
            'fields': ('socio', 'ejemplar', 'fechaInicio')
        }),
        ('Fechas', {
            'fields': ('fechaFin', 'fechaDevolucion', 'fechaProrroga')
        }),
        ('Prórrogas', {
            'fields': ('prorrogasRestantes',)
        }),
    )

    def get_readonly_fields(self, request, obj=None):
        """Impide cambiar las fechas automáticas y, una vez creado, el socio y el ejemplar."""
        campos = ['fechaInicio', 'fechaDevolucion', 'fechaProrroga']
        return [*campos, 'socio', 'ejemplar'] if obj else campos

    @admin.display(description='Socio', ordering='socio__usuario__last_name')
    def socio_display(self, obj):
        """Muestra el nombre del socio y su número."""
        return f"{obj.socio.nombre} (Socio #{obj.socio.numSocio})"

    @admin.display(description='Ejemplar', ordering='ejemplar__idEjemplar')
    def ejemplar_display(self, obj):
        """Muestra el ejemplar con el título de la obra."""
        return f"#{obj.ejemplar_id} - {obj.ejemplar.obra.titulo}"

    @admin.display(description='Estado')
    def estado_prestamo(self, obj):
        """Muestra si el préstamo está activo, devuelto o vencido."""
        if obj.fechaDevolucion:
            return '✅ Devuelto'
        return '🔴 Vencido' if obj.esta_vencido else '🟢 Activo'
