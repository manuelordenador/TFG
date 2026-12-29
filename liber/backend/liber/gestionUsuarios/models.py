"""
Modelos de usuarios.

:class:`Usuario` guarda los datos comunes y se emplea para la autenticación.
:class:`Socio` y :class:`Bibliotecario` son perfiles con los datos propios de cada
rol, vinculados uno a uno con el usuario. El administrador no tiene perfil.
"""

from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models
from django.db.models.functions import Cast, Substr
from django.utils import timezone


class UsuarioManager(UserManager):
    """Gestor de usuarios que asigna el rol de administrador a los superusuarios."""

    def create_superuser(self, username, email=None, password=None, **extra_fields):
        """
        Crea un superusuario de tipo ``ADMIN``.

        Lo utiliza también el comando ``createsuperuser`` de Django.
        """
        extra_fields.setdefault('tipo', Usuario.TipoUsuario.ADMIN)
        return super().create_superuser(username, email, password, **extra_fields)


class Usuario(AbstractUser):
    """
    Cuenta de usuario (``AUTH_USER_MODEL``).

    Hereda de ``AbstractUser`` el nombre de usuario, la contraseña, el nombre, los
    apellidos y los indicadores ``is_active``, ``is_staff`` e ``is_superuser``.
    """

    class TipoUsuario(models.TextChoices):
        """Rol del usuario, del que dependen sus permisos."""

        SOCIO = 'SOCIO', 'Socio'
        BIBLIOTECARIO = 'BIBLIOTECARIO', 'Bibliotecario'
        ADMIN = 'ADMIN', 'Administrador'

    class Genero(models.TextChoices):
        """Género del usuario."""

        HOMBRE = 'H', 'Hombre'
        MUJER = 'M', 'Mujer'
        OTRO = 'O', 'Otro'
        PREFIERO_NO_DECIRLO = 'X', 'Prefiero no decirlo'

    #: Correo obligatorio y único. Se guarda en minúsculas.
    email = models.EmailField(
        'correo electrónico',
        unique=True,
        error_messages={'unique': 'Ya existe otro usuario con este correo electrónico.'},
    )
    #: Rol del usuario.
    tipo = models.CharField(
        max_length=20,
        choices=TipoUsuario.choices,
        default=TipoUsuario.SOCIO
    )
    #: Teléfono de contacto (opcional).
    telefono = models.CharField(max_length=20, null=True, blank=True)
    #: Género (opcional).
    genero = models.CharField(
        max_length=1,
        choices=Genero.choices,
        null=True,
        blank=True,
        help_text="Género del usuario"
    )

    objects = UsuarioManager()

    @property
    def genero_display(self):
        """str: Género como texto legible, o ``Sin especificar``."""
        return self.get_genero_display() or 'Sin especificar'

    def clean(self):
        """Pasa el correo a minúsculas antes de comprobar que sea único."""
        super().clean()
        self.email = self.email.lower()

    def save(self, *args, **kwargs):
        """Guarda el usuario con el correo en minúsculas."""
        self.email = self.email.lower()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.username} ({self.get_tipo_display()})"


class Bibliotecario(models.Model):
    """Perfil con los datos laborales de un bibliotecario."""

    class Turno(models.TextChoices):
        """Turno de trabajo."""

        MANANA = 'MANANA', 'Mañana'
        TARDE = 'TARDE', 'Tarde'

    #: Usuario al que pertenece el perfil.
    usuario = models.OneToOneField(
        Usuario,
        on_delete=models.CASCADE,
        primary_key=True,
        related_name='bibliotecario_profile'
    )
    #: Número de empleado, con formato ``EMP0001``. Se asigna solo si se deja vacío.
    numEmpleado = models.CharField(max_length=20, unique=True, blank=True)
    #: Turno habitual (opcional).
    turno = models.CharField(
        max_length=10,
        choices=Turno.choices,
        blank=True,
        help_text="Turno en el que trabaja el bibliotecario"
    )

    def save(self, *args, **kwargs):
        """Asigna el siguiente número de empleado si no tiene ninguno."""
        if not self.numEmpleado:
            # Se compara como número: como texto, EMP10000 iría antes que EMP9999
            ultimo = Bibliotecario.objects.filter(
                numEmpleado__regex=r'^EMP[0-9]+$'
            ).aggregate(
                ultimo=models.Max(Cast(Substr('numEmpleado', 4), models.IntegerField()))
            )['ultimo'] or 0
            self.numEmpleado = f"EMP{ultimo + 1:04d}"
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.usuario.username} - {self.numEmpleado}"


class Socio(models.Model):
    """Perfil con el número de socio y la fecha de su última penalización."""

    class EstadoPenalizacion(models.TextChoices):
        """Situación del socio respecto a las devoluciones fuera de plazo."""

        SIN_CASTIGO = 'SIN', 'Sin castigo'
        TEMPORAL = 'TEMP', 'Temporal'
        INDEFINIDO = 'IND', 'Indefinido'

    #: Usuario al que pertenece el perfil.
    usuario = models.OneToOneField(
        Usuario,
        on_delete=models.CASCADE,
        primary_key=True,
        related_name='socio_profile'
    )
    #: Número de socio. Se asigna solo si se deja vacío.
    numSocio = models.IntegerField(unique=True, null=True, blank=True)
    #: Día de la última devolución fuera de plazo, en el que empieza la penalización
    #: temporal. Para levantarla basta con vaciar la fecha.
    fechaPenalizacion = models.DateField(
        'fecha de penalización',
        null=True,
        blank=True,
        help_text='Día en que empezó la penalización temporal. Vacíala para levantarla.',
    )

    @property
    def nombre(self):
        """str: Nombre completo o, si no lo tiene, nombre de usuario."""
        return self.usuario.get_full_name() or self.usuario.username

    @property
    def numCaducados(self):
        """
        int: Número de préstamos vencidos que siguen sin devolverse.

        Recorre ``prestamos.all()`` para aprovechar ``prefetch_related`` en los
        listados.
        """
        return sum(prestamo.esta_vencido for prestamo in self.prestamos.all())

    @property
    def finPenalizacion(self):
        """date | None: Día en que termina la penalización temporal, si ha habido alguna."""
        if self.fechaPenalizacion is None:
            return None
        return self.fechaPenalizacion + timedelta(days=settings.DIAS_CASTIGO)

    @property
    def estado_penalizacion(self):
        """
        EstadoPenalizacion: Situación del socio hoy. Se calcula, no se guarda.

        - Con algún préstamo vencido sin devolver, la penalización es indefinida.
        - Si no, es temporal durante los ``DIAS_CASTIGO`` días siguientes a la última
          devolución fuera de plazo.
        """
        if self.numCaducados:
            return self.EstadoPenalizacion.INDEFINIDO
        if self.finPenalizacion and timezone.localdate() < self.finPenalizacion:
            return self.EstadoPenalizacion.TEMPORAL
        return self.EstadoPenalizacion.SIN_CASTIGO

    @property
    def esta_penalizado(self):
        """bool: Indica si el socio está penalizado hoy, sea cual sea el motivo."""
        return self.estado_penalizacion != self.EstadoPenalizacion.SIN_CASTIGO

    def puede_darse_de_baja(self):
        """
        Comprueba si se puede eliminar la cuenta del socio.

        Al eliminarla se borran también sus préstamos, por lo que no se permite
        mientras tenga ejemplares sin devolver o esté penalizado.

        Returns:
            tuple[bool, str | None]: Si puede darse de baja y, si no, el motivo.
        """
        if self.prestamos.filter(fechaDevolucion__isnull=True).exists():
            return False, 'No se puede eliminar la cuenta: hay préstamos sin devolver.'
        if self.esta_penalizado:
            return False, 'No se puede eliminar la cuenta: hay una penalización activa.'
        return True, None

    def save(self, *args, **kwargs):
        """Asigna el siguiente número de socio si no tiene ninguno."""
        if not self.numSocio:
            ultimo = Socio.objects.aggregate(ultimo=models.Max('numSocio'))['ultimo'] or 0
            self.numSocio = ultimo + 1
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.usuario.username} - Socio #{self.numSocio}"
