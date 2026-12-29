"""
Formularios para registrar y editar obras.

Cada tipo de obra tiene el suyo, y todos heredan de :class:`ObraBaseForm`. Las
validaciones de los códigos y las restricciones de unicidad están en los modelos.
"""

import re
from datetime import timedelta

from django import forms

from .models import Autor, Grabacion, Libro, Periodico, Revista


class CodigoField(forms.CharField):
    """Campo para ISBN, ISSN o EAN: admite guiones y espacios, y los elimina."""

    def to_python(self, value):
        """Devuelve el código sin separadores y en mayúsculas."""
        return re.sub(r'[\s-]', '', super().to_python(value)).upper()

    def widget_attrs(self, widget):
        """Quita ``maxlength``: con guiones, el código ocupa más que en la base de datos."""
        attrs = super().widget_attrs(widget)
        attrs.pop('maxlength', None)
        return attrs


class DuracionField(forms.DurationField):
    """Duración en formato ``HH:MM:SS``. Django admitiría «90» como 90 segundos."""

    def to_python(self, value):
        """
        Convierte el texto en una duración.

        Raises:
            ValidationError: Si no sigue el formato ``HH:MM:SS``.
        """
        if value and not re.fullmatch(r'\d{1,2}:[0-5]\d:[0-5]\d', str(value).strip()):
            raise forms.ValidationError('Escribe la duración como HH:MM:SS, por ejemplo 01:30:00.')
        return super().to_python(value)

    def prepare_value(self, value):
        """Muestra la duración guardada en el mismo formato, aunque supere las 24 horas."""
        if isinstance(value, timedelta):
            minutos, segundos = divmod(int(value.total_seconds()), 60)
            return f'{minutos // 60:02}:{minutos % 60:02}:{segundos:02}'
        return value


class ListaIdsInput(forms.HiddenInput):
    """Campo oculto con varios identificadores separados por comas."""

    def format_value(self, value):
        """Une los identificadores en un solo texto."""
        return ','.join(str(v) for v in value or [])

    def value_from_datadict(self, data, files, name):
        """Separa los identificadores recibidos."""
        return [v for v in data.get(name, '').split(',') if v]


class ObraBaseForm(forms.ModelForm):
    """
    Campos comunes a cualquier obra.

    Los autores, la editorial y la productora viajan en campos ocultos que rellena el
    buscador de ``incializarBuscador.js``.
    """

    autor = forms.ModelMultipleChoiceField(
        queryset=Autor.objects.all(),
        widget=ListaIdsInput,
        label='Autores',
        help_text='Busca uno o varios autores. Si se desconoce, elige «Anónimo».',
        error_messages={
            'required': 'Debes seleccionar al menos un autor.',
            'invalid_choice': 'Alguno de los autores elegidos ya no existe.',
            'invalid_pk_value': 'Alguno de los autores elegidos no es válido.',
        },
    )

    class Meta:
        fields = ['titulo', 'autor', 'fechaPublicacion', 'signatura']
        # El navegador solo muestra la fecha guardada si llega en formato ISO
        widgets = {'fechaPublicacion': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo in self.fields.values():
            es_lista = isinstance(campo.widget, forms.Select)
            campo.widget.attrs['class'] = 'form-select' if es_lista else 'form-control'
        for nombre in ('materia', 'genero'):
            if nombre in self.fields:
                campo = self.fields[nombre]
                campo.queryset = campo.queryset.select_related('idSuper__idSuper')

    def elegidos(self, nombre):
        """
        Devuelve lo que hay seleccionado en un campo con buscador.

        Permite volver a mostrar la selección al editar una obra o cuando el
        formulario tiene errores.

        Args:
            nombre (str): ``autor``, ``editorial`` o ``productora``.

        Returns:
            list[dict]: Identificador y texto de cada elemento.
        """
        valor = self[nombre].value() or []
        ids = valor if isinstance(valor, list) else [valor]
        ids = [v for v in ids if str(v).isdecimal()]
        return [
            {'id': objeto.pk, 'texto': str(objeto)}
            for objeto in self.fields[nombre].queryset.filter(pk__in=ids)
        ]

    @property
    def buscadores(self):
        """list[dict]: Campos con buscador, con los datos que necesita la plantilla."""
        return [
            {'campo': self[nombre], 'elegidos': self.elegidos(nombre)}
            for nombre in ('autor', 'editorial', 'productora')
            if nombre in self.fields
        ]


class LibroForm(ObraBaseForm):
    """Datos de un libro."""

    class Meta(ObraBaseForm.Meta):
        model = Libro
        fields = [*ObraBaseForm.Meta.fields, 'editorial', 'isbn', 'materia', 'coleccion']
        field_classes = {'isbn': CodigoField}
        widgets = {**ObraBaseForm.Meta.widgets, 'editorial': forms.HiddenInput}
        error_messages = {
            'editorial': {
                'required': 'Debes seleccionar una editorial.',
                'invalid_choice': 'La editorial elegida ya no existe.',
            },
        }


class RevistaForm(ObraBaseForm):
    """Datos de un número de una revista."""

    class Meta(ObraBaseForm.Meta):
        model = Revista
        fields = [
            *ObraBaseForm.Meta.fields,
            'issn', 'numero', 'volumen', 'temporada', 'periodicidad', 'materia',
        ]
        field_classes = {'issn': CodigoField}


class PeriodicoForm(ObraBaseForm):
    """Datos de un número de un periódico."""

    class Meta(ObraBaseForm.Meta):
        model = Periodico
        fields = [
            *ObraBaseForm.Meta.fields,
            'issn', 'numero', 'edicion', 'periodicidad', 'director',
        ]
        field_classes = {'issn': CodigoField}


class GrabacionForm(ObraBaseForm):
    """Datos de una grabación. La productora es obligatoria al registrarla."""

    class Meta(ObraBaseForm.Meta):
        model = Grabacion
        fields = [
            *ObraBaseForm.Meta.fields, 'productora', 'ean', 'soporte', 'duracion', 'genero',
        ]
        field_classes = {'ean': CodigoField, 'duracion': DuracionField}
        widgets = {
            **ObraBaseForm.Meta.widgets,
            'productora': forms.HiddenInput,
            'duracion': forms.TextInput(attrs={'placeholder': 'HH:MM:SS'}),
        }
        error_messages = {
            'productora': {
                'required': 'Debes seleccionar una productora.',
                'invalid_choice': 'La productora elegida ya no existe.',
            },
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['productora'].required = True
