"""Configuración de la aplicación del catálogo."""

from django.apps import AppConfig
from django.db.models import fields

# Texto de la opción vacía en los desplegables de toda la web. El de Django 6.1 no está
# traducido al español. Se fija aquí, y no en ready(), porque el panel de administración
# carga antes los formularios.
fields.BLANK_CHOICE_LABEL = '---------'


class CatalogoConfig(AppConfig):
    """Aplicación del catálogo."""

    name = 'catalogo'
