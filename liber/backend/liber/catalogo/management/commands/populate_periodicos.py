"""Comando ``populate_periodicos``: crea periódicos de prueba."""

from django.core.management.base import BaseCommand
from faker import Faker
import random
from catalogo.models import Periodico, Autor

class Command(BaseCommand):
    """
    Crea periódicos de prueba. Requiere autores.

    Admite ``--numero`` (cantidad que se crea).
    """

    help = 'Puebla la tabla de periódicos con datos de prueba'

    def add_arguments(self, parser):
        """Declara los argumentos del comando."""
        parser.add_argument('--numero', type=int, default=10)

    def handle(self, *args, **options):
        """Crea los registros e informa del resultado."""
        n = options['numero']
        fake = Faker('es_ES')
        
        self.stdout.write(f'Creando {n} periódicos...')
        
        autores = list(Autor.objects.all())
        periodicidades = ['Diario', 'Semanal', 'Quincenal']
        ediciones = ['Nacional', 'Regional', 'Local', 'Internacional']
        
        for i in range(n):
            periodico = Periodico(
                titulo=fake.company() + ' Times',
                fechaPublicacion=fake.date_between(start_date='-5y', end_date='today'),
                signatura=f"PER-{i+1:05d}",
                issn=fake.numerify('########'),
                numero=random.randint(1, 5000),
                edicion=random.choice(ediciones),
                periodicidad=random.choice(periodicidades),
                director=fake.name(),
            )
            periodico.save()
            
            if autores:
                periodico.autor.add(random.choice(autores))
        
        self.stdout.write(self.style.SUCCESS(f'✅ {n} periódicos creados exitosamente'))