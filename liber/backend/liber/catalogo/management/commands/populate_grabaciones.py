"""Comando ``populate_grabaciones``: crea grabaciones y sus géneros de prueba."""

from django.core.management.base import BaseCommand
from faker import Faker
import random
from datetime import timedelta
from catalogo.models import Autor, Genero, Grabacion, Productora

class Command(BaseCommand):
    """
    Crea grabaciones y sus géneros de prueba. Requiere autores y productoras.

    Admite ``--numero`` (cantidad que se crea).
    """

    help = 'Puebla la tabla de grabaciones con datos de prueba'

    def add_arguments(self, parser):
        """Declara los argumentos del comando."""
        parser.add_argument('--numero', type=int, default=15)

    def handle(self, *args, **options):
        """Crea los registros e informa del resultado."""
        n = options['numero']
        fake = Faker('es_ES')
        
        self.stdout.write(f'Creando {n} grabaciones...')
        
        autores = list(Autor.objects.all())
        if not autores:
            self.stdout.write(self.style.ERROR('❌ No hay autores. Ejecuta primero: python manage.py populate_autores'))
            return
        
        productoras = list(Productora.objects.all())
        if not productoras:
            self.stdout.write(self.style.ERROR('❌ No hay productoras. Ejecuta primero: python manage.py populate_productoras'))
            return

        rutas_generos = [
            ('Rock',),
            ('Rock', 'Rock alternativo'),
            ('Rock', 'Rock duro'),
            ('Rock', 'Pop rock'),
            ('Pop',),
            ('Jazz',),
            ('Jazz', 'Smooth jazz'),
            ('Jazz', 'Bebop'),
            ('Clásica',),
            ('Clásica', 'Barroca'),
            ('Clásica', 'Romántica'),
            ('Electrónica',),
            ('Electrónica', 'House'),
            ('Electrónica', 'Techno'),
            ('Flamenco',),
            ('Flamenco', 'Rumba'),
            ('Hip-Hop',),
            ('Blues',),
            ('Reggae',),
            ('Folk',),
        ]
        for ruta in rutas_generos:
            padre = None
            for nombre in ruta:
                padre, _ = Genero.objects.get_or_create(
                    nombre=nombre,
                    idSuper=padre,
                )

        generos_terminales = list(
            Genero.objects.filter(hijos__isnull=True)
        )

        soportes = ['CD', 'DVD', 'BLURAY', 'VINILO', 'CASETE']

        for i in range(n):
            duracion_minutos = random.randint(30, 120)
            productora_seleccionada = random.choice(productoras)
            
            grabacion = Grabacion(
                titulo=fake.catch_phrase(),
                fechaPublicacion=fake.date_between(start_date='-30y', end_date='today'),
                signatura=f"GRA-{i+1:05d}",
                ean=fake.numerify('#############'),
                soporte=random.choice(soportes),
                duracion=timedelta(minutes=duracion_minutos),
                productora=productora_seleccionada,
                genero=random.choice(generos_terminales) if generos_terminales else None,
            )
            grabacion.save()
            
            if autores:
                num_autores = random.randint(1, min(2, len(autores)))
                grabacion.autor.add(*random.sample(autores, num_autores))
        
        self.stdout.write(self.style.SUCCESS(f'✅ {n} grabaciones creadas exitosamente'))