# catalogo/admin.py
from django.contrib import admin
from .models import (
    Autor, Obra, Libro, Revista, Periodico, Grabacion, Ejemplar, Materia,
    Genero,
)


@admin.register(Autor)
class AutorAdmin(admin.ModelAdmin):
    list_display = ['idAutor', 'nombre', 'apellidos']
    search_fields = ['nombre', 'apellidos']


@admin.register(Obra)
class ObraAdmin(admin.ModelAdmin):
    list_display = ['idObra', 'titulo', 'tipo', 'signatura', 'fechaPublicacion']
    list_filter = ['tipo']
    search_fields = ['titulo', 'signatura']


@admin.register(Libro)
class LibroAdmin(admin.ModelAdmin):
    list_display = ['titulo', 'isbn', 'editorial', 'materia']
    list_filter = ['materia']
    list_select_related = ['editorial', 'materia__idSuper__idSuper']
    search_fields = ['titulo', 'isbn']
    autocomplete_fields = ['materia']


@admin.register(Revista)
class RevistaAdmin(admin.ModelAdmin):
    list_display = ['titulo', 'issn', 'numero', 'periodicidad', 'materia']
    list_filter = ['materia']
    list_select_related = ['materia__idSuper__idSuper']
    search_fields = ['titulo', 'issn']
    autocomplete_fields = ['materia']


@admin.register(Periodico)
class PeriodicoAdmin(admin.ModelAdmin):
    list_display = ['titulo', 'issn', 'numero', 'director']
    search_fields = ['titulo', 'issn']

@admin.register(Grabacion)
class GrabacionAdmin(admin.ModelAdmin):
    list_display = ['titulo', 'ean', 'soporte', 'genero']
    list_filter = ['soporte', 'genero']
    list_select_related = ['genero__idSuper__idSuper']
    search_fields = ['titulo', 'ean']
    autocomplete_fields = ['genero']


@admin.register(Ejemplar)
class EjemplarAdmin(admin.ModelAdmin):
    list_display = ['idEjemplar', 'obra', 'reservado']
    search_fields = ['obra__titulo']


@admin.register(Materia, Genero)
class CategoriaAdmin(admin.ModelAdmin):
    """Admin común para Materia y Genero; __str__ ya muestra la ruta completa."""
    list_display = ['id', '__str__', 'idSuper']
    list_filter = ['idSuper']
    list_select_related = ['idSuper__idSuper']
    search_fields = ['nombre']
    autocomplete_fields = ['idSuper']
