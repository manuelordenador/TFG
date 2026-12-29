"""Tests del catálogo: clasificación, búsqueda, registro, edición y borrado."""

from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db.models import ProtectedError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from gestionUsuarios.models import Socio
from prestamos.models import Prestamo

from .forms import GrabacionForm, LibroForm, RevistaForm
from .models import (
    Autor, Editorial, Ejemplar, Genero, Grabacion, Libro, Materia, Obra, Periodico,
    Productora, Revista,
)

Usuario = get_user_model()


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


def ruta(nombre, *args):
    return reverse(f'catalogo:{nombre}', args=args)


class BaseCatalogoTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_superuser('jefe', 'jefe@example.com', 'x')
        cls.biblio = Usuario.objects.create_user(
            'biblio', 'biblio@example.com', 'x', tipo='BIBLIOTECARIO'
        )
        cls.usuario_socio = Usuario.objects.create_user('socio', 'socio@example.com', 'x')
        cls.socio = Socio.objects.create(usuario=cls.usuario_socio)
        cls.autor = Autor.objects.create(nombre='Gabriel', apellidos='García Márquez')
        cls.editorial = Editorial.objects.create(nombre='Cátedra')
        cls.productora = Productora.objects.create(nombre='Naxos')
        cls.libro = Libro.objects.create(
            titulo='Física básica', signatura='LIB-1', isbn='9788437604947',
            editorial=cls.editorial,
        )
        cls.libro.autor.add(cls.autor)
        cls.ejemplar = Ejemplar.objects.create(obra=cls.libro)

    def prestar(self, devuelto=False):
        hoy = timezone.localdate()
        return Prestamo.objects.create(
            socio=self.socio, ejemplar=self.ejemplar, fechaFin=hoy,
            fechaDevolucion=hoy if devuelto else None,
        )


class ConsultaTests(BaseCatalogoTest):
    def buscar(self, **parametros):
        pagina = self.client.get(ruta('lista_obras'), parametros).context['page_obj']
        return [obra.pk for obra in pagina]

    def test_busqueda_de_obras(self):
        for texto in ('fisica', 'FÍSICA', 'garcia', 'Gabriel García', 'garcia fisica',
                      'LIB-1', '9788437604947', '978-84-376-0494-7'):
            with self.subTest(texto=texto):
                self.assertEqual(self.buscar(busqueda=texto), [self.libro.pk])
        self.assertEqual(self.buscar(busqueda='Gabriel Pérez'), [])

    def test_busqueda_de_autores_por_nombre_completo(self):
        respuesta = self.client.get(ruta('lista_autores'), {'busqueda': 'gabriel garcia'})
        self.assertEqual(list(respuesta.context['page_obj']), [self.autor])

    def test_filtrar_por_materia_incluye_las_que_dependen_de_ella(self):
        ciencia = Materia.objects.create(nombre='Ciencia')
        fisica = Materia.objects.create(nombre='Física', idSuper=ciencia)
        cuantica = Materia.objects.create(nombre='Cuántica', idSuper=fisica)
        arte = Materia.objects.create(nombre='Arte')
        Libro.objects.filter(pk=self.libro.pk).update(materia=cuantica)

        self.assertEqual(self.buscar(materia=ciencia.pk), [self.libro.pk])
        self.assertEqual(self.buscar(materia=arte.pk), [])
        self.assertEqual(self.buscar(materia='no-es-un-numero'), [self.libro.pk])

    def test_la_paginacion_conserva_la_busqueda(self):
        for i in range(13):
            Obra.objects.create(titulo=f'R&B {i}', signatura=f'RB-{i}', tipo='LIBRO')
        respuesta = self.client.get(ruta('lista_obras'), {'busqueda': 'R&B'})
        self.assertContains(respuesta, '?busqueda=R%26B&amp;page=2')

    def test_la_portada_muestra_los_autores(self):
        respuesta = self.client.get(ruta('catalogo_home'))
        self.assertNotContains(respuesta, 'Autor desconocido')

    def test_autor_sin_apellidos(self):
        homero = Autor.objects.create(nombre='Homero')
        self.libro.autor.set([homero])
        self.assertEqual(str(homero), 'Homero')
        for url in (ruta('detalle_autor', homero.pk), ruta('detalle_obra', self.libro.pk),
                    ruta('lista_autores'), ruta('lista_obras')):
            with self.subTest(url=url):
                self.assertNotContains(self.client.get(url), 'None')

    def test_la_ficha_no_hace_mas_consultas_con_mas_ejemplares(self):
        with self.assertNumQueries(6):
            self.client.get(ruta('detalle_obra', self.libro.pk))
        for _ in range(10):
            Ejemplar.objects.create(obra=self.libro)
        with self.assertNumQueries(6):
            self.client.get(ruta('detalle_obra', self.libro.pk))

    def test_solo_se_ofrece_prestar_lo_que_puede_prestarse(self):
        revista = Revista.objects.create(
            titulo='Reciente', signatura='REV-1', issn='12345678',
            fechaPublicacion=timezone.localdate(),
        )
        ejemplar = Ejemplar.objects.create(obra=revista)
        self.client.force_login(self.biblio)
        self.assertNotContains(
            self.client.get(ruta('detalle_obra', revista.pk)),
            reverse('prestamos:prestar_ejemplar', args=[ejemplar.pk]),
        )
        self.assertContains(
            self.client.get(ruta('detalle_obra', self.libro.pk)),
            reverse('prestamos:prestar_ejemplar', args=[self.ejemplar.pk]),
        )

    def test_dias_minimos_de_las_revistas(self):
        hoy = timezone.localdate()
        for dias, puede in ((-5, False), (29, False), (30, True)):
            with self.subTest(dias=dias):
                revista = Revista(tipo='REVISTA', fechaPublicacion=hoy - timedelta(days=dias))
                self.assertEqual(revista.puede_prestarse()[0], puede)


class RegistroTests(BaseCatalogoTest):
    def setUp(self):
        self.client.force_login(self.biblio)

    def registrar(self, tipo, **datos):
        base = {'titulo': 'Nueva', 'signatura': 'N-1', 'autor': str(self.autor.pk)}
        return self.client.post(f"{ruta('registrar_ejemplar')}?tipo={tipo}", {**base, **datos})

    def registrar_libro(self, **datos):
        base = {'isbn': '978-84-376-0495-4', 'editorial': self.editorial.pk}
        return self.registrar('LIBRO', **{**base, **datos})

    def test_registrar_libro_crea_su_primer_ejemplar(self):
        otro = Autor.objects.create(nombre='Homero')
        respuesta = self.registrar_libro(autor=f'{self.autor.pk},{otro.pk}')
        libro = Libro.objects.get(signatura='N-1')
        self.assertRedirects(respuesta, ruta('detalle_obra', libro.pk))
        self.assertEqual(libro.isbn, '9788437604954')
        self.assertEqual(libro.tipo, 'LIBRO')
        self.assertCountEqual(libro.autor.all(), [self.autor, otro])
        self.assertEqual(libro.ejemplares.count(), 1)

    def test_codigos_con_formato_incorrecto(self):
        for isbn in ('abc', '123', '97884376049547'):
            with self.subTest(isbn=isbn):
                self.assertIn('isbn', self.registrar_libro(isbn=isbn).context['form'].errors)

    def test_se_admiten_codigos_con_erratas(self):
        # El dígito de control correcto sería 4
        self.assertEqual(self.registrar_libro(isbn='9788437604950').status_code, 302)

    def test_isbn_repetido(self):
        respuesta = self.registrar_libro(isbn=self.libro.isbn)
        self.assertContains(respuesta, 'Ya existe un libro con este ISBN.')

    def test_varios_numeros_de_una_revista_comparten_issn(self):
        datos = {'issn': '1234-567x', 'volumen': 1}
        self.assertEqual(self.registrar('REVISTA', **datos, numero=1).status_code, 302)
        self.assertEqual(
            self.registrar('REVISTA', **datos, numero=2, signatura='N-2').status_code, 302
        )
        self.assertContains(
            self.registrar('REVISTA', **datos, numero=2, signatura='N-3'),
            'Ya existe una revista con este ISSN, volumen y número.',
        )
        self.assertEqual(Revista.objects.filter(issn='1234567X').count(), 2)

    def test_numero_vacio_repetido(self):
        datos = {'issn': '12345678', 'periodicidad': 'Diario'}
        self.assertEqual(self.registrar('PERIODICO', **datos).status_code, 302)
        self.assertContains(
            self.registrar('PERIODICO', **datos, signatura='N-2'),
            'Ya existe un periódico con este ISSN, número y edición.',
        )
        self.assertEqual(Periodico.objects.count(), 1)

    def test_el_autor_es_obligatorio_y_existe_anonimo(self):
        self.assertContains(
            self.registrar_libro(autor=''), 'Debes seleccionar al menos un autor.'
        )
        anonimo = Autor.objects.get(nombre='Anónimo')
        self.assertEqual(self.registrar_libro(autor=anonimo.pk).status_code, 302)

    def test_entidades_inexistentes(self):
        for datos in ({'autor': '99999'}, {'autor': '²'}, {'editorial': '99999'},
                      {'editorial': '²'}, {'editorial': ''}):
            with self.subTest(datos=datos):
                respuesta = self.registrar_libro(**datos)
                self.assertEqual(respuesta.status_code, 200)
                self.assertIn(next(iter(datos)), respuesta.context['form'].errors)

    def test_un_error_no_pierde_lo_elegido(self):
        form = self.registrar_libro(titulo='').context['form']
        self.assertEqual(
            form.elegidos('autor'), [{'id': self.autor.pk, 'texto': 'Gabriel García Márquez'}]
        )
        self.assertEqual(
            form.elegidos('editorial'), [{'id': self.editorial.pk, 'texto': 'Cátedra'}]
        )

    def test_duracion_de_las_grabaciones(self):
        datos = {'ean': '1234567890123', 'soporte': 'CD', 'productora': self.productora.pk}
        for duracion in ('90', '-1:00:00', '00:00:00', '01:75:00'):
            with self.subTest(duracion=duracion):
                respuesta = self.registrar('GRABACION', **datos, duracion=duracion)
                self.assertIn('duracion', respuesta.context['form'].errors)
        self.registrar('GRABACION', **datos, duracion='30:15:00')
        grabacion = Grabacion.objects.get()
        self.assertEqual(grabacion.duracion, timedelta(hours=30, minutes=15))
        self.assertContains(
            self.client.get(ruta('editar_obra', grabacion.pk)), 'value="30:15:00"'
        )

    def test_crear_entidades_sin_duplicarlas(self):
        for nombre in ('Cátedra', ' cátedra '):
            respuesta = self.client.post(ruta('crear_editorial'), {'nombre': nombre})
            self.assertEqual(respuesta.json(), {'id': self.editorial.pk, 'texto': 'Cátedra'})
        autores = [
            self.client.post(ruta('crear_autor'), {'nombre': 'Homero'}).json() for _ in range(2)
        ]
        self.assertEqual(autores[0], autores[1])
        self.assertEqual(autores[0]['texto'], 'Homero')

    def test_crear_entidad_no_valida(self):
        for nombre in ('', 'x' * 51):
            respuesta = self.client.post(ruta('crear_productora'), {'nombre': nombre})
            self.assertEqual(respuesta.status_code, 400)
            self.assertIn('error', respuesta.json())

    def test_buscar_autores_por_nombre_completo(self):
        respuesta = self.client.get(ruta('buscar_autores'), {'q': 'gabriel garcia'})
        self.assertEqual(
            respuesta.json(),
            {'autores': [{'id': self.autor.pk, 'texto': 'Gabriel García Márquez'}]},
        )


class GestionTests(BaseCatalogoTest):
    def test_editar_obra(self):
        self.client.force_login(self.biblio)
        Libro.objects.filter(pk=self.libro.pk).update(fechaPublicacion=date(2001, 2, 3))
        respuesta = self.client.get(ruta('editar_obra', self.libro.pk))
        self.assertContains(respuesta, 'value="2001-02-03"')
        self.assertContains(respuesta, f'name="autor" value="{self.autor.pk}"')

        respuesta = self.client.post(ruta('editar_obra', self.libro.pk), {
            'titulo': 'Corregido', 'signatura': 'LIB-1', 'isbn': self.libro.isbn,
            'autor': self.autor.pk, 'editorial': self.editorial.pk,
        })
        self.assertRedirects(respuesta, ruta('detalle_obra', self.libro.pk))
        self.libro.refresh_from_db()
        self.assertEqual(self.libro.titulo, 'Corregido')
        self.assertEqual(self.libro.ejemplares.count(), 1)

    def test_formularios_de_edicion_de_cada_tipo(self):
        obras = [
            Revista.objects.create(titulo='R', signatura='R', issn='12345678', numero=1),
            Periodico.objects.create(titulo='P', signatura='P', issn='12345678', numero=1),
            Grabacion.objects.create(
                titulo='G', signatura='G', ean='1234567890123', soporte='CD',
                duracion=timedelta(hours=1), productora=self.productora,
            ),
        ]
        self.client.force_login(self.biblio)
        for obra in obras:
            with self.subTest(tipo=obra.tipo):
                self.assertContains(
                    self.client.get(ruta('editar_obra', obra.pk)), 'Guardar cambios'
                )

    def test_baja_de_un_ejemplar(self):
        self.client.force_login(self.biblio)
        prestamo = self.prestar()
        self.client.post(ruta('baja_ejemplar', self.ejemplar.pk))
        self.assertTrue(Ejemplar.objects.filter(pk=self.ejemplar.pk).exists())

        prestamo.fechaDevolucion = timezone.localdate()
        prestamo.save()
        self.client.post(ruta('baja_ejemplar', self.ejemplar.pk))
        self.assertFalse(Ejemplar.objects.filter(pk=self.ejemplar.pk).exists())

    def test_permisos(self):
        rutas = [
            ruta('registrar_ejemplar'), ruta('editar_obra', self.libro.pk),
            ruta('agregar_ejemplar', self.libro.pk), ruta('baja_ejemplar', self.ejemplar.pk),
            ruta('buscar_autores'), ruta('crear_autor'),
        ]
        for url in rutas:
            with self.subTest(url=url):
                self.client.logout()
                self.assertEqual(self.client.post(url).status_code, 302)
                self.client.force_login(self.usuario_socio)
                self.assertEqual(self.client.post(url).status_code, 403)
        self.assertEqual(Ejemplar.objects.count(), 1)

    def test_añadir_y_dar_de_baja_exigen_post(self):
        self.client.force_login(self.biblio)
        for url in (ruta('agregar_ejemplar', self.libro.pk),
                    ruta('baja_ejemplar', self.ejemplar.pk)):
            self.assertEqual(self.client.get(url).status_code, 405)


class PanelTests(BaseCatalogoTest):
    def setUp(self):
        self.client.force_login(self.admin)

    def borrar(self, modelo, pk):
        self.client.post(reverse(f'admin:catalogo_{modelo}_delete', args=[pk]), {'post': 'yes'})

    def test_no_se_borra_una_obra_prestada(self):
        prestamo = self.prestar()
        for modelo in ('obra', 'libro'):
            self.borrar(modelo, self.libro.pk)
        self.client.post(reverse('admin:catalogo_obra_changelist'), {
            'action': 'delete_selected', '_selected_action': self.libro.pk, 'post': 'yes',
        })
        self.assertTrue(Libro.objects.filter(pk=self.libro.pk).exists())

        prestamo.fechaDevolucion = timezone.localdate()
        prestamo.save()
        self.borrar('obra', self.libro.pk)
        self.assertFalse(Obra.objects.filter(pk=self.libro.pk).exists())

    def test_no_se_borra_una_editorial_con_libros(self):
        self.borrar('editorial', self.editorial.pk)
        self.assertTrue(Editorial.objects.filter(pk=self.editorial.pk).exists())
        with self.assertRaises(ProtectedError):
            self.editorial.delete()

    def test_no_se_borra_un_autor_con_obras(self):
        self.borrar('autor', self.autor.pk)
        self.assertTrue(Autor.objects.filter(pk=self.autor.pk).exists())

    def test_las_obras_solo_se_crean_desde_su_tipo(self):
        self.assertEqual(self.client.get(reverse('admin:catalogo_obra_add')).status_code, 403)
        respuesta = self.client.post(reverse('admin:catalogo_libro_add'), {
            'titulo': 'Panel', 'signatura': 'P-1', 'isbn': '84-376-0494-X',
            'autor': self.autor.pk, 'editorial': self.editorial.pk,
        })
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(Libro.objects.get(signatura='P-1').isbn, '843760494X')

    def test_paginas_del_panel(self):
        for modelo in ('autor', 'editorial', 'productora', 'obra', 'libro', 'revista',
                       'periodico', 'grabacion', 'ejemplar', 'materia', 'genero'):
            with self.subTest(modelo=modelo):
                url = reverse(f'admin:catalogo_{modelo}_changelist')
                self.assertEqual(self.client.get(url).status_code, 200)
