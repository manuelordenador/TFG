"""Materia y Genero pasan a heredar de la clase abstracta Categoria:
los campos se unifican como `nombre` e `idSuper` (columna idSuper)."""
from django.db import migrations, models
import django.db.models.deletion


def operaciones(modelo, campo_nombre, campo_padre, verbose_name_plural):
    return [
        migrations.RemoveConstraint(model_name=modelo, name=f'unique_root_{modelo}_name'),
        migrations.RemoveConstraint(model_name=modelo, name=f'unique_child_{modelo}_name'),
        migrations.RenameField(model_name=modelo, old_name=campo_nombre, new_name='nombre'),
        migrations.RenameField(model_name=modelo, old_name=campo_padre, new_name='idSuper'),
        migrations.AlterField(
            model_name=modelo,
            name='idSuper',
            field=models.ForeignKey(
                blank=True,
                db_column='idSuper',
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name='hijos',
                to=f'catalogo.{modelo}',
            ),
        ),
        migrations.AlterModelOptions(
            name=modelo,
            options={'ordering': ['nombre'], 'verbose_name_plural': verbose_name_plural},
        ),
        migrations.AddConstraint(
            model_name=modelo,
            constraint=models.UniqueConstraint(
                condition=models.Q(idSuper__isnull=True),
                fields=('nombre',),
                name=f'unique_root_{modelo}_name',
            ),
        ),
        migrations.AddConstraint(
            model_name=modelo,
            constraint=models.UniqueConstraint(
                condition=models.Q(idSuper__isnull=False),
                fields=('idSuper', 'nombre'),
                name=f'unique_child_{modelo}_name',
            ),
        ),
    ]


class Migration(migrations.Migration):

    dependencies = [
        ('catalogo', '0009_hierarchical_categories'),
    ]

    operations = (
        operaciones('materia', 'materia', 'idSuperMateria', 'Materias')
        + operaciones('genero', 'genero', 'idSuperGenero', 'Géneros')
    )
