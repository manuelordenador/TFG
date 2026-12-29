"""
Rutas de usuarios, bajo el prefijo ``/usuarios/``.

======================================= ========================================
Ruta                                    Función
======================================= ========================================
``login/``, ``logout/``                 Inicio y cierre de sesión
``registro/``                           Registro público de socios
``reset-password/`` y ``reset/…``       Recuperación de la contraseña por correo
``perfil/``                             Perfil del usuario
``configuracion-cuenta/``               Edición de los datos propios
``cambiar-contrasena/``                 Cambio de contraseña
``baja-cuenta/``                        Baja del propio socio
``lista_usuarios/``                     Lista y búsqueda de usuarios
``alta_socio/``                         Alta de un socio por el personal
``crear_bibliotecario/``                Alta de un bibliotecario
``<pk>/``, ``<pk>/editar/``,            Ficha, edición y eliminación de un
``<pk>/eliminar/``                      usuario
======================================= ========================================

El inicio y cierre de sesión y todo lo relativo a contraseñas utilizan las vistas
de ``django.contrib.auth``.
"""

from django.contrib.auth import views as auth_views
from django.urls import path, reverse_lazy

from . import views
from .decorators import solo_invitados

app_name = 'gestionUsuarios'

urlpatterns = [
    # Inicio de sesión y registro
    path('login/', auth_views.LoginView.as_view(
        template_name='login.html',
        redirect_authenticated_user=True,
    ), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('registro/', views.registro_view, name='registro'),

    # Recuperación de contraseña
    path('reset-password/', solo_invitados(auth_views.PasswordResetView.as_view(
        template_name='password_reset.html',
        email_template_name='password_reset_email.html',
        subject_template_name='password_reset_subject.txt',
        success_url=reverse_lazy('gestionUsuarios:password_reset_done'),
    )), name='reset_password'),
    path('reset-password-sent/', solo_invitados(auth_views.PasswordResetDoneView.as_view(
        template_name='password_reset_done.html',
    )), name='password_reset_done'),
    path('reset/<uidb64>/<token>/', solo_invitados(auth_views.PasswordResetConfirmView.as_view(
        template_name='password_reset_confirm.html',
        success_url=reverse_lazy('gestionUsuarios:password_reset_complete'),
    )), name='password_reset_confirm'),
    path('reset-password-complete/', solo_invitados(auth_views.PasswordResetCompleteView.as_view(
        template_name='password_reset_complete.html',
    )), name='password_reset_complete'),

    # Cuenta propia
    path('perfil/', views.perfil_view, name='perfil'),
    path('configuracion-cuenta/', views.configuracion_cuenta, name='configuracion_cuenta'),
    path('baja-cuenta/', views.baja_cuenta, name='baja_cuenta'),
    path('cambiar-contrasena/', auth_views.PasswordChangeView.as_view(
        template_name='password_change_form.html',
        success_url=reverse_lazy('gestionUsuarios:password_change_done'),
    ), name='password_change'),
    path('cambiar-contrasena/hecho/', auth_views.PasswordChangeDoneView.as_view(
        template_name='password_change_done.html',
    ), name='password_change_done'),

    # Gestión de otros usuarios
    path('lista_usuarios/', views.lista_usuarios, name='lista_usuarios'),
    path('alta_socio/', views.alta_socio_view, name='alta_socio'),
    path('crear_bibliotecario/', views.crear_bibliotecario_view, name='crear_bibliotecario'),
    path('<int:pk>/', views.detalle_usuario, name='detalle_usuario'),
    path('<int:pk>/editar/', views.editar_usuario, name='editar_usuario'),
    path('<int:pk>/eliminar/', views.eliminar_usuario, name='eliminar_usuario'),
]
