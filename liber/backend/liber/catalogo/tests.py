from django.test import TestCase
from django.core.exceptions import ValidationError
from django.urls import reverse
from .forms import GrabacionForm, LibroForm, RevistaForm
from .models import Editorial, Genero, Libro, Materia


class CategoryHierarchyTests(TestCase):
    def test_category_path_includes_every_ancestor(self):
        novela = Materia.objects.create(nombre='Novela')
        historica = Materia.objects.create(
            nombre='Histórica',
            idSuper=novela,
        )
        terror = Materia.objects.create(
            nombre='Terror',
            idSuper=historica,
        )

        self.assertEqual(terror.ruta, 'Novela > Histórica > Terror')
        self.assertEqual(str(terror), terror.ruta)

    def test_category_cannot_be_moved_under_its_descendant(self):
        rock = Genero.objects.create(nombre='Rock')
        alternativo = Genero.objects.create(
            nombre='Alternativo',
            idSuper=rock,
        )
        rock.idSuper = alternativo

        with self.assertRaises(ValidationError):
            rock.save()

    def test_catalogue_forms_label_categories_with_their_path(self):
        novela = Materia.objects.create(nombre='Novela')
        historica = Materia.objects.create(
            nombre='Histórica',
            idSuper=novela,
        )
        terror = Materia.objects.create(
            nombre='Terror',
            idSuper=historica,
        )
        jazz = Genero.objects.create(nombre='Jazz')
        bebop = Genero.objects.create(nombre='Bebop', idSuper=jazz)

        self.assertEqual(
            LibroForm().fields['materia'].label_from_instance(terror),
            'Novela > Histórica > Terror',
        )
        self.assertEqual(
            RevistaForm().fields['materia'].label_from_instance(terror),
            'Novela > Histórica > Terror',
        )
        self.assertEqual(
            GrabacionForm().fields['genero'].label_from_instance(bebop),
            'Jazz > Bebop',
        )

    def test_public_catalogue_displays_the_full_matter_path(self):
        novela = Materia.objects.create(nombre='Novela')
        historica = Materia.objects.create(
            nombre='Histórica',
            idSuper=novela,
        )
        terror = Materia.objects.create(
            nombre='Terror',
            idSuper=historica,
        )
        editorial = Editorial.objects.create(nombre='Editorial de prueba')
        libro = Libro.objects.create(
            titulo='Libro de prueba',
            signatura='LIB-TEST',
            isbn='9781234567890',
            editorial=editorial,
            materia=terror,
        )

        for url in (
            reverse('catalogo:lista_obras'),
            reverse('catalogo:detalle_obra', kwargs={'pk': libro.pk}),
        ):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertContains(
                    response,
                    'Novela &gt; Histórica &gt; Terror',
                    html=False,
                )
