"""Comando ``limpiar_prestamos``: elimina los préstamos devueltos hace tiempo."""

from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from prestamos.models import Prestamo


class Command(BaseCommand):
    """
    Elimina los préstamos devueltos hace más de ``DIAS_BORRADO_PRESTAMOS`` días.

    Los préstamos activos no se tocan. En Docker lo ejecuta cada semana el servicio
    ``cron``. Admite ``--dias`` para usar otro plazo.
    """

    help = 'Elimina préstamos devueltos hace más de N días'

    def add_arguments(self, parser):
        """Declara los argumentos del comando."""
        parser.add_argument(
            '--dias',
            type=int,
            default=settings.DIAS_BORRADO_PRESTAMOS,
            help='Antigüedad mínima (en días) de los préstamos devueltos a borrar',
        )

    def handle(self, *args, **options):
        """Borra los préstamos e informa de cuántos eran."""
        dias = options['dias']
        if dias < 0:
            raise CommandError('El número de días no puede ser negativo.')
        borrados, _ = Prestamo.objects.filter(
            fechaDevolucion__lt=timezone.localdate() - timedelta(days=dias)
        ).delete()
        self.stdout.write(
            self.style.SUCCESS(f'{borrados} préstamos devueltos eliminados (>{dias} días).')
        )
