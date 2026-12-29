"""Comando ``populate_admin``: crea el administrador inicial."""

import os

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

Usuario = get_user_model()


class Command(BaseCommand):
    """
    Crea el superusuario ``admin`` si no existe.

    La contraseña se lee de la variable de entorno ``ADMIN_PASSWORD``. Si falta,
    se usa ``admin`` en desarrollo (``DEBUG=True``) y en producción no se crea.
    """

    help = 'Crea el superusuario "admin" con la contraseña de ADMIN_PASSWORD'

    def handle(self, *args, **options):
        """Crea el administrador o explica por qué no lo hace."""
        if Usuario.objects.filter(username='admin').exists():
            self.stdout.write(self.style.WARNING('⚠️ El usuario "admin" ya existe. No se crea de nuevo.'))
            return

        password = os.environ.get('ADMIN_PASSWORD') or ('admin' if settings.DEBUG else None)
        if not password:
            self.stdout.write(self.style.WARNING(
                '⚠️ No se crea el usuario "admin": define ADMIN_PASSWORD o usa createsuperuser.'
            ))
            return

        Usuario.objects.create_superuser(username='admin', email='admin@liber.local', password=password)
        self.stdout.write(self.style.SUCCESS('✅ Superusuario "admin" creado'))
