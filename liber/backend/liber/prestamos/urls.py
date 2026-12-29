"""Rutas de préstamos, bajo el prefijo ``/prestamos/``."""

from django.urls import path
from . import views

app_name = 'prestamos'

urlpatterns = [
    path('', views.lista_prestamos, name='lista_prestamos'),
    path('prestar/<int:pk>/', views.prestar_ejemplar, name='prestar_ejemplar'),
    path('devolver/<int:pk>/', views.devolver_ejemplar, name='devolver_ejemplar'),
    path('prorrogar_prestamo/<int:pk>/', views.prorrogar_prestamo, name='prorrogar_prestamo'),
    # Búsqueda de socios en formulario
    path('api/buscar-socios/', views.buscar_socios, name='buscar_socios'),
]
