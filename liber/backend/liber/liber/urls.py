"""
Rutas principales del proyecto.

=============== ==================================================
Ruta            Destino
=============== ==================================================
``/``           Página de inicio (:func:`liber.views.home`)
``/admin/``     Panel de administración de Django
``/usuarios/``  Rutas de :mod:`gestionUsuarios.urls`
``/catalogo/``  Rutas de :mod:`catalogo.urls`
``/prestamos/`` Rutas de :mod:`prestamos.urls`
``/health/``    Comprobación de estado (:func:`liber.views.health`)
=============== ==================================================
"""

from django.contrib import admin
from django.urls import path, include
from . import views

urlpatterns = [
    path('admin/', admin.site.urls),
    path('',views.home, name='home'),
    path('usuarios/', include('gestionUsuarios.urls')),
    path('catalogo/', include('catalogo.urls')),
    path('prestamos/', include('prestamos.urls')),
    path('health/', views.health, name='health'),
]
