"""Tests de cuentas, permisos, bajas y penalizaciones."""

from datetime import timedelta
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from catalogo.models import Ejemplar, Obra
from prestamos.models import Prestamo

from .forms import RegistroBibliotecarioForm, RegistroSocioForm
from .models import Bibliotecario, Socio

Usuario = get_user_model()
CLAVE = 'clave-Segura-123'


def ruta(nombre, *args):
    return reverse(f'gestionUsuarios:{nombre}', args=args)


class BaseUsuariosTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_superuser('jefe', 'jefe@example.com', CLAVE)
        cls.biblio = Usuario.objects.create_user(
            'biblio', 'biblio@example.com', CLAVE, tipo='BIBLIOTECARIO'
        )
        Bibliotecario.objects.create(usuario=cls.biblio)
        cls.usuario_socio = Usuario.objects.create_user('socio', 'socio@example.com', CLAVE)
        cls.socio = Socio.objects.create(usuario=cls.usuario_socio)

    def prestar(self, devuelto=False):
        obra = Obra.objects.create(titulo='Obra', signatura='T-1', tipo='LIBRO')
        hoy = timezone.localdate()
        return Prestamo.objects.create(
            socio=self.socio,
            ejemplar=Ejemplar.objects.create(obra=obra),
            fechaFin=hoy + timedelta(days=5),
            fechaDevolucion=hoy if devuelto else None,
        )


class ModeloUsuarioTests(BaseUsuariosTest):
    def test_superusuario_es_admin(self):
        self.assertEqual(self.admin.tipo, 'ADMIN')

    def test_correo_unico_sin_distinguir_mayusculas(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Usuario.objects.create_user('otro', 'SOCIO@Example.com', CLAVE)

    def test_numero_de_empleado_pasa_de_9999(self):
        numeros = []
        Bibliotecario.objects.filter(usuario=self.biblio).update(numEmpleado='EMP9999')
        for nombre in ('b1', 'b2'):
            usuario = Usuario.objects.create_user(nombre, f'{nombre}@example.com', CLAVE)
            numeros.append(Bibliotecario.objects.create(usuario=usuario).numEmpleado)
        self.assertEqual(numeros, ['EMP10000', 'EMP10001'])

    def test_penalizacion_temporal_sin_fecha_empieza_hoy(self):
        self.socio.estado_penalizacion = Socio.EstadoPenalizacion.TEMPORAL
        self.socio.save()
        self.assertEqual(self.socio.fechaPenalizacion, timezone.localdate())
        self.assertTrue(self.socio.esta_penalizado)


class RegistroTests(BaseUsuariosTest):
    def datos(self, **cambios):
        return {
            'username': 'nuevo', 'first_name': 'Ana', 'last_name': 'Ruiz',
            'email': 'nuevo@example.com', 'password1': CLAVE, 'password2': CLAVE, **cambios,
        }

    def test_registro_crea_socio_e_inicia_sesion(self):
        self.client.post(ruta('registro'), self.datos())
        usuario = Usuario.objects.get(username='nuevo')
        self.assertEqual(usuario.tipo, 'SOCIO')
        self.assertTrue(hasattr(usuario, 'socio_profile'))
        self.assertEqual(self.client.get(ruta('perfil')).status_code, 200)

    def test_admin_crea_bibliotecario(self):
        self.client.force_login(self.admin)
        self.client.post(ruta('crear_bibliotecario'), self.datos(turno='TARDE'))
        self.assertEqual(Usuario.objects.get(username='nuevo').bibliotecario_profile.turno, 'TARDE')

    def test_correo_repetido_o_vacio_no_es_valido(self):
        for formulario in (RegistroSocioForm, RegistroBibliotecarioForm):
            for email in ('Socio@example.com', ''):
                with self.subTest(formulario=formulario.__name__, email=email):
                    self.assertIn('email', formulario(self.datos(email=email)).errors)


class SesionTests(BaseUsuariosTest):
    def test_login_vuelve_a_la_pagina_pedida(self):
        r = self.client.get(ruta('perfil'))
        r = self.client.post(r.url, {'username': 'socio', 'password': CLAVE})
        self.assertRedirects(r, ruta('perfil'))

    def test_logout_solo_por_post(self):
        self.client.force_login(self.usuario_socio)
        self.assertEqual(self.client.get(ruta('logout')).status_code, 405)
        self.assertRedirects(self.client.post(ruta('logout')), ruta('login'))

    def test_cambio_de_contrasena(self):
        self.client.force_login(self.usuario_socio)
        r = self.client.post(ruta('password_change'), {
            'old_password': CLAVE, 'new_password1': 'otra-Clave-456', 'new_password2': 'otra-Clave-456',
        })
        self.assertRedirects(r, ruta('password_change_done'))


class PermisosTests(BaseUsuariosTest):
    def test_acceso_segun_el_tipo(self):
        casos = [
            (None, 'lista_usuarios', 302), (self.usuario_socio, 'lista_usuarios', 403),
            (self.biblio, 'lista_usuarios', 200), (self.admin, 'lista_usuarios', 200),
            (self.biblio, 'crear_bibliotecario', 403), (self.admin, 'crear_bibliotecario', 200),
        ]
        for usuario, nombre, codigo in casos:
            with self.subTest(usuario=usuario, vista=nombre):
                self.client.logout()
                if usuario:
                    self.client.force_login(usuario)
                self.assertEqual(self.client.get(ruta(nombre)).status_code, codigo)

    def test_bibliotecario_no_ve_administradores(self):
        self.client.force_login(self.biblio)
        self.assertNotContains(self.client.get(ruta('lista_usuarios')), 'jefe@example.com')
        for vista in ('detalle_usuario', 'editar_usuario', 'eliminar_usuario'):
            self.assertEqual(self.client.get(ruta(vista, self.admin.pk)).status_code, 404)

    def test_bibliotecario_no_gestiona_a_otro_bibliotecario(self):
        self.client.force_login(self.biblio)
        self.client.post(ruta('eliminar_usuario', self.biblio.pk))
        self.assertTrue(Usuario.objects.filter(pk=self.biblio.pk).exists())

    def test_admin_no_puede_desactivarse(self):
        self.client.force_login(self.admin)
        self.client.post(ruta('editar_usuario', self.admin.pk), {
            'username': 'jefe', 'first_name': 'Nombre', 'email': 'jefe@example.com',
        })
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.first_name, 'Nombre')
        self.assertTrue(self.admin.is_active)

    def test_busqueda_sin_tildes(self):
        Usuario.objects.filter(pk=self.usuario_socio.pk).update(first_name='Álvaro')
        self.client.force_login(self.biblio)
        r = self.client.get(ruta('lista_usuarios'), {'busqueda': 'alvaro'})
        self.assertContains(r, 'socio@example.com')

    def test_ficha_muestra_genero(self):
        Usuario.objects.filter(pk=self.usuario_socio.pk).update(genero='M')
        self.client.force_login(self.biblio)
        self.assertContains(self.client.get(ruta('detalle_usuario', self.usuario_socio.pk)), 'Mujer')


class BajaTests(BaseUsuariosTest):
    def existe(self):
        return Usuario.objects.filter(pk=self.usuario_socio.pk).exists()

    def test_baja_sin_prestamos_pendientes(self):
        self.prestar(devuelto=True)
        self.client.force_login(self.usuario_socio)
        self.client.post(ruta('baja_cuenta'))
        self.assertFalse(self.existe())

    def test_no_se_elimina_con_prestamos_sin_devolver(self):
        self.prestar()
        self.client.force_login(self.usuario_socio)
        self.client.post(ruta('baja_cuenta'))
        self.assertTrue(self.existe())
        self.client.force_login(self.biblio)
        self.client.post(ruta('eliminar_usuario', self.usuario_socio.pk))
        self.assertTrue(self.existe())

    def test_no_se_elimina_penalizado(self):
        self.socio.estado_penalizacion = Socio.EstadoPenalizacion.TEMPORAL
        self.socio.save()
        self.client.force_login(self.usuario_socio)
        self.client.post(ruta('baja_cuenta'))
        self.assertTrue(self.existe())

    def test_panel_de_administracion_tampoco_lo_elimina(self):
        self.prestar()
        self.client.force_login(self.admin)
        self.client.post(
            reverse('admin:gestionUsuarios_usuario_delete', args=[self.usuario_socio.pk]), {'post': 'yes'}
        )
        self.assertTrue(self.existe())
        self.client.post(reverse('admin:gestionUsuarios_usuario_changelist'), {
            'action': 'delete_selected', '_selected_action': [self.usuario_socio.pk], 'post': 'yes',
        })
        self.assertTrue(self.existe())


class AdminTests(BaseUsuariosTest):
    def test_crear_usuario_ajusta_perfil_y_permisos(self):
        self.client.force_login(self.admin)
        for tipo, staff, superusuario in (
            ('SOCIO', False, False), ('BIBLIOTECARIO', True, False), ('ADMIN', True, True),
        ):
            with self.subTest(tipo=tipo):
                self.client.post(reverse('admin:gestionUsuarios_usuario_add'), {
                    'username': tipo.lower() + '2', 'email': f'{tipo}2@example.com', 'tipo': tipo,
                    'usable_password': 'true', 'password1': CLAVE, 'password2': CLAVE,
                })
                usuario = Usuario.objects.get(username=tipo.lower() + '2')
                self.assertEqual((usuario.is_staff, usuario.is_superuser), (staff, superusuario))
                self.assertEqual(hasattr(usuario, 'socio_profile'), tipo == 'SOCIO')
                self.assertEqual(hasattr(usuario, 'bibliotecario_profile'), tipo == 'BIBLIOTECARIO')

    def crear_admin(self, entorno):
        with patch.dict('os.environ', {'ADMIN_PASSWORD': entorno}):
            call_command('populate_admin', stdout=StringIO())
        return Usuario.objects.filter(username='admin').first()

    def test_populate_admin_en_produccion_exige_contrasena(self):
        self.assertIsNone(self.crear_admin(''))
        self.assertTrue(self.crear_admin(CLAVE).check_password(CLAVE))

    @override_settings(DEBUG=True)
    def test_populate_admin_en_desarrollo(self):
        self.assertTrue(self.crear_admin('').check_password('admin'))
