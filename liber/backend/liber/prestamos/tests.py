"""Tests de préstamos, devoluciones, prórrogas y penalizaciones."""

from datetime import timedelta
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import CommandError, call_command
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from catalogo.models import Ejemplar, Obra
from gestionUsuarios.models import Socio
from prestamos.models import Prestamo

Usuario = get_user_model()
CLAVE = 'clave-Segura-123'
Estado = Socio.EstadoPenalizacion


def dia(diferencia):
    """Fecha a tantos días de hoy."""
    return timezone.localdate() + timedelta(days=diferencia)


def ruta(nombre, *args):
    return reverse(f'prestamos:{nombre}', args=args)


@override_settings(
    DIAS_PRESTAMO=20, PRORROGAS_INICIALES=3, DIAS_PRORROGA=5, DIAS_CASTIGO=10,
    LIMITES_PRESTAMO={'LIBRO': 3, 'GRABACION': 2, 'REVISTA': 1},
)
class BasePrestamosTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_superuser('jefe', 'jefe@example.com', CLAVE)
        cls.biblio = Usuario.objects.create_user(
            'biblio', 'biblio@example.com', CLAVE, tipo='BIBLIOTECARIO'
        )
        cls.socio = cls.crear_socio('socio', first_name='Ana', last_name='López')

    @staticmethod
    def crear_socio(username, **datos):
        usuario = Usuario.objects.create_user(
            username, f'{username}@example.com', CLAVE, **datos
        )
        return Socio.objects.create(usuario=usuario)

    @staticmethod
    def crear_ejemplar(tipo='LIBRO'):
        numero = Ejemplar.objects.count() + 1
        obra = Obra.objects.create(titulo=f'Obra {numero}', signatura=f'TEST-{numero}', tipo=tipo)
        return Ejemplar.objects.create(obra=obra)

    def crear_prestamo(self, vence=5, socio=None, **datos):
        """Crea un préstamo sin comprobar las reglas."""
        return Prestamo.objects.create(
            socio=socio or self.socio, ejemplar=self.crear_ejemplar(), fechaFin=dia(vence), **datos
        )

    def penalizar(self, dias):
        """Deja al socio con una devolución tardía de hace tantos días."""
        self.socio.fechaPenalizacion = dia(-dias)
        self.socio.save()

    def assertEstado(self, estado):
        self.assertEqual(Socio.objects.get(pk=self.socio.pk).estado_penalizacion, estado)

    def assertMensaje(self, respuesta, texto):
        mensajes = [str(m) for m in respuesta.context['messages']]
        self.assertTrue(any(texto in m for m in mensajes), mensajes)


class PenalizacionTests(BasePrestamosTest):
    def test_socio_nuevo_no_esta_penalizado(self):
        self.assertFalse(self.socio.esta_penalizado)
        self.assertEstado(Estado.SIN_CASTIGO)

    def test_el_ultimo_dia_de_plazo_no_penaliza(self):
        self.crear_prestamo(vence=0)
        self.assertEstado(Estado.SIN_CASTIGO)

    def test_prestamo_vencido_penaliza_indefinidamente(self):
        self.crear_prestamo(vence=-1)
        self.assertTrue(self.socio.esta_penalizado)
        self.assertEstado(Estado.INDEFINIDO)

    def test_prestamo_vencido_prevalece_sobre_el_castigo_temporal(self):
        self.penalizar(0)
        self.crear_prestamo(vence=-1)
        self.assertEstado(Estado.INDEFINIDO)

    def test_castigo_temporal_dura_los_dias_configurados(self):
        self.penalizar(9)
        self.assertEstado(Estado.TEMPORAL)
        self.assertEqual(self.socio.finPenalizacion, dia(1))
        self.penalizar(10)
        self.assertEstado(Estado.SIN_CASTIGO)

    def test_ampliar_el_plazo_levanta_la_penalizacion(self):
        prestamo = self.crear_prestamo(vence=-1)
        self.assertEstado(Estado.INDEFINIDO)
        prestamo.fechaFin = dia(3)
        prestamo.save()
        self.assertEstado(Estado.SIN_CASTIGO)
        prestamo.devolver()
        self.assertEqual(Socio.objects.get(pk=self.socio.pk).puede_darse_de_baja(), (True, None))

    def test_perfil_con_castigo_terminado_permite_prorrogar(self):
        self.penalizar(10)
        self.crear_prestamo()
        self.client.force_login(self.socio.usuario)
        respuesta = self.client.get(reverse('gestionUsuarios:perfil'))
        self.assertTrue(respuesta.context['hay_acciones'])
        self.assertContains(respuesta, 'Prorrogar')

    def test_perfil_penalizado_no_muestra_acciones(self):
        self.penalizar(0)
        self.crear_prestamo()
        self.client.force_login(self.socio.usuario)
        respuesta = self.client.get(reverse('gestionUsuarios:perfil'))
        self.assertNotContains(respuesta, 'Prorrogar</a>')
        self.assertContains(respuesta, 'Fin de la penalización temporal')
        self.assertContains(respuesta, f'{dia(10):%d/%m/%Y}')
        self.assertContains(respuesta, '<th>', count=7)
        self.assertContains(respuesta, '<td>', count=7)


class PrestarTests(BasePrestamosTest):
    def setUp(self):
        self.client.force_login(self.biblio)
        self.ejemplar = self.crear_ejemplar()

    def prestar(self, ejemplar=None, socio=None):
        return self.client.post(
            ruta('prestar_ejemplar', (ejemplar or self.ejemplar).pk),
            {'socio': socio or self.socio.pk}, follow=True,
        )

    def assertNoPrestado(self, ejemplar=None):
        self.assertIsNone((ejemplar or self.ejemplar).prestamo_activo)

    def test_prestar_usa_los_plazos_configurados(self):
        self.assertMensaje(self.prestar(), 'Préstamo registrado')
        prestamo = self.ejemplar.prestamo_activo
        self.assertEqual(prestamo.socio, self.socio)
        self.assertEqual(prestamo.fechaInicio, dia(0))
        self.assertEqual(prestamo.fechaFin, dia(20))
        self.assertEqual(prestamo.prorrogasRestantes, 3)

    def test_no_se_presta_a_un_socio_penalizado(self):
        self.crear_prestamo(vence=-1)
        respuesta = self.prestar()
        self.assertMensaje(respuesta, 'Ana López está penalizado')
        self.assertContains(respuesta, 'socio@example.com')  # conserva el socio elegido
        self.assertNoPrestado()

    def test_no_se_presta_a_una_cuenta_desactivada(self):
        Usuario.objects.filter(pk=self.socio.pk).update(is_active=False)
        self.assertContains(self.prestar(), 'su cuenta está desactivada')
        self.assertNoPrestado()
        with self.assertRaisesMessage(ValidationError, 'está desactivada'):
            Prestamo.prestar(self.ejemplar, self.socio)

    def test_socio_no_valido(self):
        for valor in ('', 'x', '\u00b2', '999999'):
            with self.subTest(valor=valor):
                respuesta = self.client.post(
                    ruta('prestar_ejemplar', self.ejemplar.pk), {'socio': valor}
                )
                self.assertEqual(respuesta.status_code, 200)
                self.assertTrue(respuesta.context['form'].errors)
        self.assertNoPrestado()

    def test_limite_por_tipo_de_obra(self):
        for _ in range(3):
            self.crear_prestamo()
        self.crear_prestamo(fechaDevolucion=dia(0))
        self.assertMensaje(self.prestar(), 'límite: 3')
        self.assertNoPrestado()
        self.assertMensaje(self.prestar(self.crear_ejemplar('GRABACION')), 'Préstamo registrado')

    def test_los_devueltos_no_cuentan_para_el_limite(self):
        for _ in range(3):
            self.crear_prestamo(fechaDevolucion=dia(0))
        self.assertMensaje(self.prestar(), 'Préstamo registrado')

    def test_no_se_presta_un_periodico(self):
        ejemplar = self.crear_ejemplar('PERIODICO')
        self.prestar(ejemplar)
        self.assertNoPrestado(ejemplar)

    def test_no_se_presta_dos_veces(self):
        prestamo = self.crear_prestamo()
        self.assertMensaje(
            self.prestar(prestamo.ejemplar, self.crear_socio('otro').pk), 'ya está prestado'
        )
        self.assertEqual(prestamo.ejemplar.prestamos.count(), 1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Prestamo.objects.create(socio=self.socio, ejemplar=prestamo.ejemplar)

    def test_un_socio_no_puede_prestar(self):
        self.client.force_login(self.socio.usuario)
        self.assertEqual(
            self.client.post(
                ruta('prestar_ejemplar', self.ejemplar.pk), {'socio': self.socio.pk}
            ).status_code, 403,
        )
        self.assertNoPrestado()


class DevolverTests(BasePrestamosTest):
    def setUp(self):
        self.client.force_login(self.biblio)

    def devolver(self, prestamo, **datos):
        return self.client.post(ruta('devolver_ejemplar', prestamo.pk), datos, follow=True)

    def test_devolver_en_plazo_no_penaliza(self):
        prestamo = self.crear_prestamo(vence=0)
        self.devolver(prestamo)
        prestamo.refresh_from_db()
        self.assertEqual(prestamo.fechaDevolucion, dia(0))
        self.assertEstado(Estado.SIN_CASTIGO)

    def test_devolver_en_plazo_no_altera_el_castigo_temporal(self):
        self.penalizar(3)
        self.devolver(self.crear_prestamo())
        self.socio.refresh_from_db()
        self.assertEqual(self.socio.fechaPenalizacion, dia(-3))

    def test_devolver_el_ultimo_vencido_inicia_el_castigo_temporal(self):
        primero, segundo = self.crear_prestamo(vence=-1), self.crear_prestamo(vence=-1)
        self.devolver(primero)
        self.assertEstado(Estado.INDEFINIDO)
        self.devolver(segundo)
        self.assertEstado(Estado.TEMPORAL)
        self.socio.refresh_from_db()
        self.assertEqual(self.socio.fechaPenalizacion, dia(0))

    def test_devolver_tarde_reinicia_el_castigo_temporal(self):
        self.penalizar(3)
        self.devolver(self.crear_prestamo(vence=-1))
        self.socio.refresh_from_db()
        self.assertEqual(self.socio.fechaPenalizacion, dia(0))

    def test_devolver_dos_veces(self):
        prestamo = self.crear_prestamo(fechaDevolucion=dia(-4), vence=-6)
        self.assertMensaje(self.devolver(prestamo), 'ya fue devuelto')
        respuesta = self.client.get(ruta('devolver_ejemplar', prestamo.pk), follow=True)
        self.assertMensaje(respuesta, 'ya fue devuelto')
        prestamo.refresh_from_db()
        self.assertEqual(prestamo.fechaDevolucion, dia(-4))
        self.assertEstado(Estado.SIN_CASTIGO)

    def test_la_confirmacion_no_devuelve(self):
        prestamo = self.crear_prestamo(vence=-1)
        self.assertContains(
            self.client.get(ruta('devolver_ejemplar', prestamo.pk)), 'El plazo ha vencido'
        )
        prestamo.refresh_from_db()
        self.assertIsNone(prestamo.fechaDevolucion)

    def test_vuelve_a_la_pagina_indicada_solo_si_es_de_esta_web(self):
        for destino, esperado in (
            ('/prestamos/?vencidos=on', '/prestamos/?vencidos=on'),
            ('//malo.example/', None), ('https://malo.example/', None), ('', None),
        ):
            with self.subTest(destino=destino):
                prestamo = self.crear_prestamo()
                respuesta = self.client.post(
                    ruta('devolver_ejemplar', prestamo.pk), {'next': destino}
                )
                ficha = reverse('catalogo:detalle_obra', args=[prestamo.ejemplar.obra_id])
                self.assertRedirects(
                    respuesta, esperado or ficha, fetch_redirect_response=False
                )

    def test_un_socio_no_puede_devolver(self):
        prestamo = self.crear_prestamo()
        self.client.force_login(self.socio.usuario)
        self.assertEqual(self.devolver(prestamo).status_code, 403)
        prestamo.refresh_from_db()
        self.assertIsNone(prestamo.fechaDevolucion)


class ProrrogarTests(BasePrestamosTest):
    def setUp(self):
        self.client.force_login(self.socio.usuario)

    def prorrogar(self, prestamo):
        return self.client.post(ruta('prorrogar_prestamo', prestamo.pk), follow=True)

    def test_prorrogar_hasta_agotarlas(self):
        prestamo = self.crear_prestamo(vence=0)
        for restantes in (2, 1, 0):
            self.assertMensaje(self.prorrogar(prestamo), f'Prórrogas restantes: {restantes}')
        prestamo.refresh_from_db()
        self.assertEqual(prestamo.fechaFin, dia(15))
        self.assertEqual(prestamo.fechaProrroga, dia(0))
        self.assertMensaje(self.prorrogar(prestamo), 'no le quedan prórrogas')

    def test_no_se_prorroga(self):
        for datos, motivo in (
            ({'fechaDevolucion': dia(0)}, 'ya fue devuelto'),
            ({'vence': -1}, 'préstamo vencido'),
            ({'prorrogasRestantes': 0}, 'no le quedan'),
            ({}, 'está penalizado'),  # por el vencido anterior
        ):
            with self.subTest(motivo=motivo):
                prestamo = self.crear_prestamo(**datos)
                fecha = prestamo.fechaFin
                self.assertMensaje(self.prorrogar(prestamo), motivo)
                respuesta = self.client.get(
                    ruta('prorrogar_prestamo', prestamo.pk), follow=True
                )
                self.assertMensaje(respuesta, motivo)
                prestamo.refresh_from_db()
                self.assertEqual(prestamo.fechaFin, fecha)

    @override_settings(DIAS_PRORROGA=7)
    def test_la_confirmacion_muestra_la_nueva_fecha(self):
        prestamo = self.crear_prestamo(vence=1)
        respuesta = self.client.get(ruta('prorrogar_prestamo', prestamo.pk))
        self.assertContains(respuesta, f'<strong>{dia(8):%d/%m/%Y}</strong>')

    def test_solo_el_dueno_o_el_personal(self):
        prestamo = self.crear_prestamo()
        self.client.force_login(self.crear_socio('otro').usuario)
        self.assertEqual(self.prorrogar(prestamo).status_code, 403)
        self.client.force_login(self.biblio)
        self.assertMensaje(self.prorrogar(prestamo), 'Prórroga aplicada')


class ListadoTests(BasePrestamosTest):
    def setUp(self):
        self.client.force_login(self.biblio)
        self.activo = self.crear_prestamo(vence=5)
        self.vencido = self.crear_prestamo(
            vence=-2, socio=self.crear_socio('luis', first_name='Luis', last_name='Gómez')
        )
        self.crear_prestamo(fechaDevolucion=dia(0))

    def listar(self, **filtros):
        respuesta = self.client.get(ruta('lista_prestamos'), filtros)
        self.assertEqual(respuesta.status_code, 200)
        return list(respuesta.context['page_obj'])

    def test_muestra_los_activos_por_fecha_limite(self):
        self.assertEqual(self.listar(), [self.vencido, self.activo])
        self.assertEqual(self.listar(vencidos='on'), [self.vencido])

    def test_buscador(self):
        obra = self.activo.ejemplar.obra
        for texto in ('ana lopez', obra.titulo, obra.signatura):
            with self.subTest(texto=texto):
                self.assertEqual(self.listar(busqueda=texto), [self.activo])
        self.assertIn(self.vencido, self.listar(busqueda=str(self.vencido.socio.numSocio)))
        self.assertIn(self.vencido, self.listar(busqueda=str(self.vencido.ejemplar_id)))
        self.assertEqual(self.listar(busqueda='nadie'), [])

    def test_las_consultas_no_crecen_con_los_prestamos(self):
        with self.assertNumQueries(6):
            self.listar()
        for n in range(5):
            self.crear_prestamo(socio=self.crear_socio(f's{n}'))
        with self.assertNumQueries(6):
            self.listar()

    def test_solo_para_el_personal(self):
        self.client.force_login(self.socio.usuario)
        self.assertEqual(self.client.get(ruta('lista_prestamos')).status_code, 403)


class BuscarSociosTests(BasePrestamosTest):
    def buscar(self, texto):
        self.client.force_login(self.biblio)
        respuesta = self.client.get(ruta('buscar_socios'), {'q': texto})
        return [socio['id'] for socio in respuesta.json()['socios']]

    def test_busca_por_nombre_correo_o_numero(self):
        for texto in ('ana lopez', 'López', 'socio@example', str(self.socio.numSocio)):
            with self.subTest(texto=texto):
                self.assertEqual(self.buscar(texto), [self.socio.pk])
        for texto in ('', 'a', '\u00b2', '99'):
            with self.subTest(texto=texto):
                self.assertEqual(self.buscar(texto), [])

    def test_no_muestra_cuentas_desactivadas(self):
        Usuario.objects.filter(pk=self.socio.pk).update(is_active=False)
        self.assertEqual(self.buscar('ana'), [])


class PanelTests(BasePrestamosTest):
    def setUp(self):
        self.client.force_login(self.admin)

    def crear(self, ejemplar):
        return self.client.post(reverse('admin:prestamos_prestamo_add'), {
            'socio': self.socio.pk, 'ejemplar': ejemplar.pk,
            'fechaFin': dia(20), 'prorrogasRestantes': 3,
        })

    def test_aplica_las_mismas_reglas(self):
        periodico = self.crear_ejemplar('PERIODICO')
        self.assertEqual(self.crear(periodico).status_code, 200)
        self.assertIsNone(periodico.prestamo_activo)

        prestado = self.crear_prestamo().ejemplar
        self.assertContains(self.crear(prestado), 'ya está prestado')

        libre = self.crear_ejemplar()
        self.assertEqual(self.crear(libre).status_code, 302)
        self.assertIsNotNone(libre.prestamo_activo)

    def test_se_corrige_pero_no_se_devuelve(self):
        prestamo = self.crear_prestamo(vence=-1)
        respuesta = self.client.post(
            reverse('admin:prestamos_prestamo_change', args=[prestamo.pk]),
            {'fechaFin': dia(4), 'prorrogasRestantes': 1, 'fechaDevolucion': dia(0)},
        )
        self.assertEqual(respuesta.status_code, 302)
        prestamo.refresh_from_db()
        self.assertEqual((prestamo.fechaFin, prestamo.prorrogasRestantes), (dia(4), 1))
        self.assertIsNone(prestamo.fechaDevolucion)

    def test_paginas_del_panel(self):
        prestamo = self.crear_prestamo()
        for url in (
            reverse('admin:prestamos_prestamo_changelist') + '?q=ana',
            reverse('admin:prestamos_prestamo_change', args=[prestamo.pk]),
            reverse('admin:gestionUsuarios_socio_changelist'),
        ):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)


class LimpiarPrestamosTests(BasePrestamosTest):
    def test_borra_solo_los_devueltos_hace_tiempo(self):
        self.crear_prestamo(fechaDevolucion=dia(-31))
        reciente = self.crear_prestamo(fechaDevolucion=dia(-30))
        activo = self.crear_prestamo(vence=-90)
        salida = StringIO()
        call_command('limpiar_prestamos', dias=30, stdout=salida)
        self.assertIn('1 préstamos', salida.getvalue())
        self.assertCountEqual(Prestamo.objects.all(), [reciente, activo])

    def test_no_admite_dias_negativos(self):
        with self.assertRaises(CommandError):
            call_command('limpiar_prestamos', dias=-1)


class MigracionesTests(TestCase):
    @override_settings(DIAS_PRESTAMO=1, PRORROGAS_INICIALES=9)
    def test_la_politica_no_genera_migraciones(self):
        call_command('makemigrations', check=True, dry_run=True, stdout=StringIO())
