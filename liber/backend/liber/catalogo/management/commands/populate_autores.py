"""Comando ``populate_autores``: crea autores de prueba."""

from django.core.management.base import BaseCommand
from faker import Faker
from catalogo.models import Autor

class Command(BaseCommand):
    """
    Crea autores de prueba.

    Admite ``--numero`` (cantidad que se crea).
    """

    help = 'Puebla la tabla de autores con datos de prueba'

    def add_arguments(self, parser):
        """Declara los argumentos del comando."""
        parser.add_argument(
            '--numero',
            type=int,
            default=30,
            help='Número de autores a crear (default: 30)'
        )

    def handle(self, *args, **options):
        """Crea los registros e informa del resultado."""
        n = options['numero']
        fake = Faker('es_ES')
        
        self.stdout.write(f'Creando {n} autores...')
        
        for i in range(n):
            autor = Autor(
                nombre=fake.first_name(),
                apellidos=f"{fake.last_name()} {fake.last_name()}",
            )
            autor.save()
        
        self.stdout.write(self.style.SUCCESS(f'✅ {n} autores creados exitosamente'))