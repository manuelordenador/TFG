"""Comando ``populate_all``: puebla la base de datos con datos de prueba."""

from django.core.management.base import BaseCommand
from django.core.management import call_command
from django.db import transaction

from catalogo.models import Obra

class Command(BaseCommand):
    """
    Ejecuta en orden todos los comandos ``populate_*`` del proyecto.

    El orden importa: los autores, editoriales y productoras deben existir antes
    que las obras, y las obras antes que los ejemplares.

    Uso::

        python manage.py populate_all

    En Docker se lanza al arrancar si ``RUN_POPULATE=true``. Si ya hay obras
    registradas no hace nada, para no repetir los datos en cada arranque. Si
    algún comando falla, se deshacen todos los cambios.
    """

    help = 'Puebla TODA la base de datos del catálogo de una sola vez'

    @transaction.atomic
    def handle(self, *args, **options):
        """Llama a cada comando con una cantidad fija de registros."""
        if Obra.objects.exists():
            self.stdout.write('La base de datos ya contiene obras: no se puebla.')
            return

        self.stdout.write('POBLANDO BASE DE DATOS...')
        
        call_command('populate_autores', numero=30)
        call_command('populate_editoriales', numero=30)
        call_command('populate_productoras', numero=30)
        call_command('populate_libros', numero=30)
        call_command('populate_revistas', numero=20)
        call_command('populate_periodicos', numero=10)
        call_command('populate_grabaciones', numero=15)
        call_command('populate_ejemplares', por_obra=2)
        call_command('populate_socios', numero=30)
        call_command('populate_admin')
        
        self.stdout.write(self.style.SUCCESS('BASE DE DATOS POBLADA CORRECTAMENTE'))