"""Panel de administración de usuarios, socios y bibliotecarios."""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Bibliotecario, Socio, Usuario


class SocioInline(admin.StackedInline):
    """Datos de socio dentro de la ficha del usuario."""

    model = Socio
    can_delete = False
    verbose_name_plural = 'Datos de Socio'


class BibliotecarioInline(admin.StackedInline):
    """Datos de bibliotecario dentro de la ficha del usuario."""

    model = Bibliotecario
    can_delete = False
    verbose_name_plural = 'Datos de Bibliotecario'


@admin.register(Usuario)
class CustomUserAdmin(UserAdmin):
    """Gestión de cuentas. El perfil y los permisos se ajustan al tipo de usuario."""

    list_display = ['username', 'email', 'tipo', 'is_staff', 'is_superuser']
    list_filter = ['tipo', 'is_staff']

    # campos para edición
    fieldsets = UserAdmin.fieldsets + (
        ('Datos Adicionales', {'fields': ('tipo', 'telefono', 'genero')}),
    )

    # campos para creación
    add_fieldsets = UserAdmin.add_fieldsets + (
        ('Datos Adicionales', {
            'fields': ('first_name', 'last_name', 'email', 'tipo', 'telefono', 'genero')
        }),
    )

    def get_inlines(self, request, obj):
        """Muestra solo el perfil del tipo de usuario; al crearlo, ninguno."""
        if obj and obj.tipo == Usuario.TipoUsuario.SOCIO:
            return [SocioInline]
        if obj and obj.tipo == Usuario.TipoUsuario.BIBLIOTECARIO:
            return [BibliotecarioInline]
        return []

    def save_model(self, request, obj, form, change):
        """
        Guarda el usuario y crea el perfil de su tipo si no lo tiene.

        Al crear la cuenta o cambiar su tipo, ajusta también ``is_staff`` e
        ``is_superuser``.
        """
        if not change or 'tipo' in form.changed_data:
            obj.is_staff = obj.tipo != Usuario.TipoUsuario.SOCIO
            obj.is_superuser = obj.tipo == Usuario.TipoUsuario.ADMIN
        super().save_model(request, obj, form, change)

        if obj.tipo == Usuario.TipoUsuario.SOCIO:
            Socio.objects.get_or_create(usuario=obj)
        elif obj.tipo == Usuario.TipoUsuario.BIBLIOTECARIO:
            Bibliotecario.objects.get_or_create(usuario=obj)


@admin.register(Socio)
class SocioAdmin(admin.ModelAdmin):
    """Gestión de los perfiles de socio."""

    list_display = ['usuario', 'numSocio', 'esta_penalizado']
    list_select_related = ['usuario']
    search_fields = [
        'usuario__username', 'usuario__first_name', 'usuario__last_name', 'usuario__email', 'numSocio',
    ]
    raw_id_fields = ['usuario']

    def get_queryset(self, request):
        """Carga los préstamos, necesarios para saber si el socio está penalizado."""
        return super().get_queryset(request).prefetch_related('prestamos')

    @admin.display(description='Penalizado', boolean=True)
    def esta_penalizado(self, obj):
        """Muestra si el socio está penalizado hoy."""
        return obj.esta_penalizado

    def has_delete_permission(self, request, obj=None):
        """
        Impide borrar a un socio que no puede darse de baja.

        Django consulta este permiso también al borrar su usuario, ya sea desde su
        ficha o seleccionándolo en la lista.
        """
        if obj and not obj.puede_darse_de_baja()[0]:
            return False
        return super().has_delete_permission(request, obj)


@admin.register(Bibliotecario)
class BibliotecarioAdmin(admin.ModelAdmin):
    """Gestión de los perfiles de bibliotecario."""

    list_display = ['usuario', 'numEmpleado', 'turno']
    search_fields = ['usuario__username', 'numEmpleado']
    raw_id_fields = ['usuario']
