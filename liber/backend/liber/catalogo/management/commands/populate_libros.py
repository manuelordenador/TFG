"""Comando ``populate_libros``: crea libros y sus materias de prueba."""

from django.core.management.base import BaseCommand
from faker import Faker
import random
from catalogo.models import Autor, Editorial, Libro, Materia

class Command(BaseCommand):
    """
    Crea libros y sus materias de prueba. Requiere autores y editoriales.

    Admite ``--numero`` (cantidad que se crea).
    """

    help = 'Puebla la tabla de libros con datos de prueba'

    def add_arguments(self, parser):
        """Declara los argumentos del comando."""
        parser.add_argument(
            '--numero',
            type=int,
            default=30,
            help='Número de libros a crear (default: 30)'
        )

    def handle(self, *args, **options):
        """Crea los registros e informa del resultado."""
        n = options['numero']
        fake = Faker('es_ES')
        
        self.stdout.write(f'Creando {n} libros...')
        
        # Obtener autores existentes
        autores = list(Autor.objects.all())
        if not autores:
            self.stdout.write(self.style.ERROR('❌ No hay autores. Ejecuta primero: python manage.py populate_autores'))
            return
        
        editoriales = list(Editorial.objects.all())
        if not editoriales:
            self.stdout.write(self.style.ERROR('❌ No hay editoriales. Ejecuta primero: python manage.py populate_editoriales'))
            return
        
        rutas_materias = [
            ('Novela',),
            ('Novela', 'Policíaca'),
            ('Novela', 'Ciencia ficción'),
            ('Novela', 'Romántica'),
            ('Novela', 'Aventura'),
            ('Novela', 'Histórica'),
            ('Novela', 'Histórica', 'Terror'),
            ('Novela', 'Fantástica'),
            ('Novela', 'Dramática'),
            ('Novela', 'Comedia'),
            ('Novela', 'Satírica'),
            ('Poesía',),
            ('Ensayo',),
            ('Ciencia',),
            ('Historia',),
            ('Biografía',),
            ('Cómic',),
            ('Arte',),
            ('Filosofía',),
            ('Tecnología',),
        ]
        for ruta in rutas_materias:
            padre = None
            for nombre in ruta:
                padre, _ = Materia.objects.get_or_create(
                    nombre=nombre,
                    idSuper=padre,
                )

        materias_terminales = list(
            Materia.objects.filter(hijos__isnull=True)
        )
        
        for i in range(n):
            editorial_seleccionada = random.choice(editoriales)
            # 1. Crear obra base
            obra = Libro(
                titulo=fake.sentence(nb_words=4).replace('.', ''),
                fechaPublicacion=fake.date_between(start_date='-50y', end_date='today'),
                signatura=f"LIB-{i+1:05d}",
                isbn=fake.isbn13().replace('-', ''),
                editorial=editorial_seleccionada,
                materia=random.choice(materias_terminales) if materias_terminales else None,
                coleccion=fake.word().capitalize() if random.choice([True, False]) else None,
            )
            obra.save()
            
            # 2. Asociar 1-3 autores aleatorios
            num_autores = random.randint(1, min(3, len(autores)))
            autores_seleccionados = random.sample(autores, num_autores)
            obra.autor.add(*autores_seleccionados)
        
        self.stdout.write(self.style.SUCCESS(f'✅ {n} libros creados exitosamente'))