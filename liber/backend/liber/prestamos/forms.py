"""Formulario para prestar un ejemplar."""

from django import forms

from gestionUsuarios.models import Socio


def texto_socio(socio):
    """Devuelve el texto con el que se muestra un socio en el buscador."""
    return f'{socio.nombre} (Nº {socio.numSocio}, {socio.usuario.email})'


class PrestarForm(forms.Form):
    """
    Elección del socio.

    El campo es oculto: lo rellena el buscador de ``incializarBuscador.js``.
    """

    socio = forms.ModelChoiceField(
        queryset=Socio.objects.filter(usuario__is_active=True).select_related('usuario'),
        widget=forms.HiddenInput,
        help_text='Busca por nombre, correo o número de socio.',
        error_messages={
            'required': 'Debes seleccionar un socio.',
            'invalid_choice': 'El socio elegido no existe o su cuenta está desactivada.',
        },
    )

    @property
    def elegidos(self):
        """list[dict]: Socio seleccionado, para volver a mostrarlo si hay errores."""
        valor = str(self['socio'].value())
        if not valor.isdecimal():
            return []
        socios = self.fields['socio'].queryset.filter(pk=valor)
        return [{'id': socio.pk, 'texto': texto_socio(socio)} for socio in socios]
