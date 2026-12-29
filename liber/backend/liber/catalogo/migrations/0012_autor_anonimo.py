"""Crea el autor «Anónimo» y se lo asigna a las obras que no tienen ninguno."""
from django.db import migrations


def crear_anonimo(apps, schema_editor):
    Autor = apps.get_model('catalogo', 'Autor')
    Obra = apps.get_model('catalogo', 'Obra')
    anonimo = Autor.objects.filter(nombre__iexact='Anónimo').first()
    if anonimo is None:
        anonimo = Autor.objects.create(nombre='Anónimo')
    anonimo.obras.add(*Obra.objects.filter(autor=None))


class Migration(migrations.Migration):

    dependencies = [
        ('catalogo', '0011_issn_por_numero_y_sin_reservas'),
    ]

    operations = [
        migrations.RunPython(crear_anonimo, migrations.RunPython.noop),
    ]
