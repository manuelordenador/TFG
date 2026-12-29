"""Configuración de Sphinx para la documentación de Liber."""

import os
import sys
from pathlib import Path

import django

# Django debe estar inicializado para que autodoc pueda importar los modelos.
# No se conecta a la base de datos, por lo que basta con una clave ficticia.
RAIZ_CODIGO = Path(__file__).resolve().parent.parent / 'liber' / 'backend' / 'liber'
sys.path.insert(0, str(RAIZ_CODIGO))
os.environ['DJANGO_SETTINGS_MODULE'] = 'liber.settings'
os.environ.setdefault('SECRET_KEY', 'solo-para-documentacion')
django.setup()

# Proyecto
project = 'Liber'
author = 'Manuel Martín Castelao'
copyright = '2026, Manuel Martín Castelao'
language = 'es'

# Extensiones
extensions = [
    'sphinx.ext.apidoc',    # genera una página por módulo en cada compilación
    'sphinx.ext.autodoc',   # extrae los docstrings
    'sphinx.ext.napoleon',  # admite docstrings de estilo Google y NumPy
    'sphinx_markdown_builder',
]
exclude_patterns = ['_build', 'api/*/modules.rst']

# Archivos que no se documentan (settings.py, para no publicar nunca credenciales;
# liber/forms.py no se usa y no se puede importar).
EXCLUIDOS = [
    '*/migrations*', '*/tests.py',
    'liber/settings.py', 'liber/asgi.py', 'liber/wsgi.py', 'liber/forms.py',
]

# Una entrada por aplicación. Las páginas de api/ se generan solas: no editarlas.
apidoc_modules = [
    {
        'path': str(RAIZ_CODIGO / app),
        'destination': f'api/{app}',
        'exclude_patterns': [str(RAIZ_CODIGO / patron) for patron in EXCLUIDOS],
        'separate_modules': True,
        'module_first': True,
    }
    for app in ('liber', 'gestionUsuarios', 'catalogo', 'prestamos')
]

autodoc_member_order = 'bysource'

# Salida HTML
html_theme = 'sphinx_rtd_theme'
