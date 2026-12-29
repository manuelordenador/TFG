"""Rutas del catálogo, bajo el prefijo ``/catalogo/``."""

from django.urls import path
from . import views

app_name = 'catalogo'

urlpatterns = [
    # OPAC principal
    path('', views.catalogo_home, name='catalogo_home'),
    # Obras
    path('obras/', views.lista_obras, name='lista_obras'),
    path('obras/<int:pk>/', views.detalle_obra, name='detalle_obra'),
    # Autores
    path('autores/', views.lista_autores, name='lista_autores'),
    path('autores/<int:pk>/', views.detalle_autor, name='detalle_autor'),
    # Búsqueda de entidades en formulario
    path('api/buscar-autores/', views.buscar_autores, name='buscar_autores'),
    path('api/buscar-editoriales/', views.buscar_editoriales, name='buscar_editoriales'),
    path('api/buscar-productoras/', views.buscar_productoras, name='buscar_productoras'),
    # Gestión de obras y ejemplares
    path('registrar/', views.registrar_ejemplar, name='registrar_ejemplar'),
    path('obras/<int:pk>/editar/', views.editar_obra, name='editar_obra'),
    path('obras/<int:pk>/agregar-ejemplar/', views.agregar_ejemplar, name='agregar_ejemplar'),
    path('ejemplares/<int:pk>/baja/', views.baja_ejemplar, name='baja_ejemplar'),
    # Creación de entidades en formulario
    path('api/crear-autor/', views.crear_autor, name='crear_autor'),
    path('api/crear-editorial/', views.crear_editorial, name='crear_editorial'),
    path('api/crear-productora/', views.crear_productora, name='crear_productora'),
]