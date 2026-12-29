from django.db import migrations, models
import django.db.models.deletion
from django.db.migrations.exceptions import IrreversibleError


def migrate_categories(apps, schema_editor):
    database = schema_editor.connection.alias
    Materia = apps.get_model('catalogo', 'Materia')
    Submateria = apps.get_model('catalogo', 'Submateria')
    Libro = apps.get_model('catalogo', 'Libro')
    Revista = apps.get_model('catalogo', 'Revista')
    Genero = apps.get_model('catalogo', 'Genero')
    Subgenero = apps.get_model('catalogo', 'Subgenero')
    Grabacion = apps.get_model('catalogo', 'Grabacion')

    for submateria in Submateria.objects.using(database).all().iterator():
        materia = Materia.objects.using(database).create(
            materia=submateria.nombre,
            idSuperMateria_id=submateria.materia_id,
        )
        Libro.objects.using(database).filter(
            submateria_id=submateria.pk
        ).update(materia_id=materia.pk)

    for subgenero in Subgenero.objects.using(database).all().iterator():
        genero = Genero.objects.using(database).create(
            genero=subgenero.nombre,
            idSuperGenero_id=subgenero.genero_id,
        )
        Grabacion.objects.using(database).filter(
            subgenero_id=subgenero.pk
        ).update(genero_id=genero.pk)

    for revista in Revista.objects.using(database).all().iterator():
        nombre = (revista.materia or '').strip()
        if not nombre:
            continue
        if len(nombre) > 50:
            raise RuntimeError(
                f'La materia de la revista {revista.pk} supera los 50 caracteres; '
                'corrige ese valor antes de migrar.'
            )
        materia, _ = Materia.objects.using(database).get_or_create(
            materia=nombre,
            idSuperMateria_id=None,
        )
        Revista.objects.using(database).filter(pk=revista.pk).update(
            materia_ref_id=materia.pk
        )

    # PostgreSQL no permite alterar una tabla con claves foráneas pendientes de
    # comprobar, así que se comprueban antes de seguir con la migración
    schema_editor.connection.check_constraints()


def prevent_lossy_reverse(apps, schema_editor):
    raise IrreversibleError(
        'La jerarquía autorreferenciada admite más niveles que el esquema anterior.'
    )


class Migration(migrations.Migration):

    dependencies = [
        ('catalogo', '0008_activar_unaccent'),
    ]

    operations = [
        migrations.RenameField(
            model_name='materia',
            old_name='nombre',
            new_name='materia',
        ),
        migrations.RenameField(
            model_name='genero',
            old_name='nombre',
            new_name='genero',
        ),
        migrations.AlterModelOptions(
            name='materia',
            options={
                'ordering': ['materia'],
                'verbose_name_plural': 'Materias',
            },
        ),
        migrations.AlterModelOptions(
            name='genero',
            options={
                'ordering': ['genero'],
                'verbose_name_plural': 'Géneros',
            },
        ),
        migrations.AlterField(
            model_name='materia',
            name='materia',
            field=models.CharField(max_length=50),
        ),
        migrations.AlterField(
            model_name='genero',
            name='genero',
            field=models.CharField(max_length=50),
        ),
        migrations.AlterField(
            model_name='submateria',
            name='materia',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name='legacy_submaterias',
                to='catalogo.materia',
            ),
        ),
        migrations.AlterField(
            model_name='subgenero',
            name='genero',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name='legacy_subgeneros',
                to='catalogo.genero',
            ),
        ),
        migrations.AddField(
            model_name='materia',
            name='idSuperMateria',
            field=models.ForeignKey(
                blank=True,
                db_column='idSuperMateria',
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name='submaterias',
                to='catalogo.materia',
            ),
        ),
        migrations.AddField(
            model_name='genero',
            name='idSuperGenero',
            field=models.ForeignKey(
                blank=True,
                db_column='idSuperGenero',
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name='subgeneros',
                to='catalogo.genero',
            ),
        ),
        migrations.AddField(
            model_name='revista',
            name='materia_ref',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='revistas',
                to='catalogo.materia',
            ),
        ),
        migrations.RunPython(migrate_categories, prevent_lossy_reverse),
        migrations.RemoveField(
            model_name='libro',
            name='submateria',
        ),
        migrations.RemoveField(
            model_name='grabacion',
            name='subgenero',
        ),
        migrations.RemoveField(
            model_name='revista',
            name='materia',
        ),
        migrations.RenameField(
            model_name='revista',
            old_name='materia_ref',
            new_name='materia',
        ),
        migrations.DeleteModel(
            name='Submateria',
        ),
        migrations.DeleteModel(
            name='Subgenero',
        ),
        migrations.AddConstraint(
            model_name='materia',
            constraint=models.UniqueConstraint(
                condition=models.Q(idSuperMateria__isnull=True),
                fields=('materia',),
                name='unique_root_materia_name',
            ),
        ),
        migrations.AddConstraint(
            model_name='materia',
            constraint=models.UniqueConstraint(
                condition=models.Q(idSuperMateria__isnull=False),
                fields=('idSuperMateria', 'materia'),
                name='unique_child_materia_name',
            ),
        ),
        migrations.AddConstraint(
            model_name='genero',
            constraint=models.UniqueConstraint(
                condition=models.Q(idSuperGenero__isnull=True),
                fields=('genero',),
                name='unique_root_genero_name',
            ),
        ),
        migrations.AddConstraint(
            model_name='genero',
            constraint=models.UniqueConstraint(
                condition=models.Q(idSuperGenero__isnull=False),
                fields=('idSuperGenero', 'genero'),
                name='unique_child_genero_name',
            ),
        ),
    ]
