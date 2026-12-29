"""
Modelo de préstamos y reglas que los rigen.

Las reglas están en el modelo para que se apliquen igual en la web y en el panel de
administración. Las operaciones que no las cumplen lanzan ``ValidationError`` con el
motivo.
"""

from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.utils import timezone

from catalogo.models import Ejemplar
from gestionUsuarios.models import Socio


# Los valores por defecto son funciones, y no los propios ajustes, para que cambiar la
# configuración no obligue a crear una migración.

def fecha_fin_inicial():
    """Devuelve la fecha límite de un préstamo que empieza hoy."""
    return timezone.localdate() + timedelta(days=settings.DIAS_PRESTAMO)


def prorrogas_iniciales():
    """Devuelve el número de prórrogas de un préstamo nuevo."""
    return settings.PRORROGAS_INICIALES


class Prestamo(models.Model):
    """
    Préstamo de un ejemplar a un socio.

    Está activo mientras no tenga ``fechaDevolucion``. Un ejemplar solo puede tener un
    préstamo activo.
    """

    socio = models.ForeignKey(Socio, on_delete=models.CASCADE, related_name='prestamos')
    ejemplar = models.ForeignKey(Ejemplar, on_delete=models.CASCADE, related_name='prestamos')
    fechaInicio = models.DateField('fecha de inicio', default=timezone.localdate, editable=False)
    #: Último día para devolver el ejemplar sin retraso.
    fechaFin = models.DateField('fecha límite', default=fecha_fin_inicial)
    #: Vacía mientras el préstamo está activo.
    fechaDevolucion = models.DateField('fecha de devolución', null=True, blank=True)
    #: Día en que se aplicó la última prórroga.
    fechaProrroga = models.DateField('fecha de la última prórroga', null=True, blank=True)
    prorrogasRestantes = models.PositiveIntegerField(
        'prórrogas restantes', default=prorrogas_iniciales
    )

    class Meta:
        verbose_name = 'préstamo'
        constraints = [
            models.UniqueConstraint(
                fields=['ejemplar'],
                condition=models.Q(fechaDevolucion__isnull=True),
                name='unique_prestamo_activo',
                violation_error_message='El ejemplar ya está prestado.',
            ),
        ]

    def __str__(self):
        return f"Préstamo {self.pk} - {self.socio} - {self.ejemplar}"

    def clean(self):
        """
        Comprueba las reglas de un préstamo nuevo. Los ya registrados no se revisan.

        Raises:
            ValidationError: Si la obra no puede prestarse, el ejemplar ya está
                prestado, o el socio está desactivado, penalizado o en su límite.
        """
        super().clean()
        if self._state.adding and self.socio_id and self.ejemplar_id:
            obra = self.ejemplar.obra
            puede, motivo = obra.puede_prestarse()
            if not puede:
                raise ValidationError(motivo)
            if self.ejemplar.prestamo_activo:
                raise ValidationError(f'El ejemplar #{self.ejemplar_id} ya está prestado.')
            if not self.socio.usuario.is_active:
                raise ValidationError(f'La cuenta de {self.socio.nombre} está desactivada.')
            if self.socio.esta_penalizado:
                raise ValidationError(
                    f'{self.socio.nombre} está penalizado y no puede tomar préstamos.'
                )
            self._comprobar_limite(obra)

    def _comprobar_limite(self, obra):
        """Comprueba el máximo de préstamos activos del socio para el tipo de la obra."""
        limite = settings.LIMITES_PRESTAMO[obra.tipo]
        activos = self.socio.prestamos.filter(
            fechaDevolucion__isnull=True, ejemplar__obra__tipo=obra.tipo
        ).count()
        if activos >= limite:
            raise ValidationError(
                f'{self.socio.nombre} ya tiene {activos} préstamo(s) de tipo '
                f'{obra.get_tipo_display()} (límite: {limite}).'
            )

    @property
    def esta_vencido(self):
        """bool: Indica si ha pasado la fecha límite sin que se haya devuelto."""
        return self.fechaDevolucion is None and self.fechaFin < timezone.localdate()

    @property
    def fecha_con_prorroga(self):
        """date: Fecha límite que tendría el préstamo al prorrogarlo."""
        return self.fechaFin + timedelta(days=settings.DIAS_PRORROGA)

    @classmethod
    @transaction.atomic
    def prestar(cls, ejemplar, socio):
        """
        Registra el préstamo de un ejemplar con los plazos configurados.

        Bloquea el ejemplar y el socio mientras se comprueban las reglas, para que dos
        préstamos simultáneos no puedan incumplirlas.

        Args:
            ejemplar (Ejemplar): Ejemplar que se presta.
            socio (Socio): Socio que se lo lleva.

        Returns:
            Prestamo: Préstamo registrado.

        Raises:
            ValidationError: Si no se cumple alguna regla de :meth:`clean`.
        """
        prestamo = cls(
            ejemplar=Ejemplar.objects.select_for_update().get(pk=ejemplar.pk),
            socio=Socio.objects.select_for_update().get(pk=socio.pk),
        )
        prestamo.clean()
        prestamo.save()
        return prestamo

    @transaction.atomic
    def devolver(self):
        """
        Registra la devolución con fecha de hoy.

        Si se devuelve fuera de plazo, empieza la penalización temporal del socio. No
        se nota mientras le queden otros préstamos vencidos, porque hasta entonces la
        penalización es indefinida.

        Raises:
            ValidationError: Si el préstamo ya estaba devuelto.
        """
        self._bloquear()
        if self.fechaDevolucion:
            raise ValidationError(f'El préstamo #{self.pk} ya fue devuelto.')
        tarde = self.esta_vencido
        self.fechaDevolucion = timezone.localdate()
        self.save(update_fields=['fechaDevolucion'])
        if tarde:
            self.socio.fechaPenalizacion = self.fechaDevolucion
            self.socio.save(update_fields=['fechaPenalizacion'])

    def puede_prorrogarse(self):
        """
        Comprueba si el préstamo admite una prórroga hoy.

        Returns:
            tuple[bool, str | None]: Si puede prorrogarse y, si no, el motivo.
        """
        if self.fechaDevolucion:
            return False, 'Este préstamo ya fue devuelto.'
        if self.esta_vencido:
            return False, 'No se puede prorrogar un préstamo vencido: hay que devolverlo.'
        if self.prorrogasRestantes == 0:
            return False, 'A este préstamo no le quedan prórrogas.'
        if self.socio.esta_penalizado:
            return False, 'No se puede prorrogar: el socio está penalizado.'
        return True, None

    @transaction.atomic
    def prorrogar(self):
        """
        Amplía la fecha límite ``DIAS_PRORROGA`` días y descuenta una prórroga.

        Raises:
            ValidationError: Si no se cumple :meth:`puede_prorrogarse`.
        """
        self._bloquear()
        puede, motivo = self.puede_prorrogarse()
        if not puede:
            raise ValidationError(motivo)
        self.fechaFin = self.fecha_con_prorroga
        self.fechaProrroga = timezone.localdate()
        self.prorrogasRestantes -= 1
        self.save(update_fields=['fechaFin', 'fechaProrroga', 'prorrogasRestantes'])

    def _bloquear(self):
        """Relee el préstamo y lo bloquea, por si otra petición lo está cambiando."""
        self.refresh_from_db(from_queryset=Prestamo.objects.select_for_update())
