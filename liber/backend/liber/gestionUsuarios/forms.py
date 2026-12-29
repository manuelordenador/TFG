"""
Formularios de usuarios.

El modelo :class:`~gestionUsuarios.models.Usuario` ya comprueba que el correo sea
obligatorio y único, por lo que los formularios no repiten esa validación.
"""

from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.db import transaction

from .models import Bibliotecario, Socio, Usuario

WIDGETS = {
    'username': forms.TextInput(attrs={'class': 'form-control'}),
    'first_name': forms.TextInput(attrs={'class': 'form-control'}),
    'last_name': forms.TextInput(attrs={'class': 'form-control'}),
    'email': forms.EmailInput(attrs={'class': 'form-control'}),
    'telefono': forms.TextInput(attrs={'class': 'form-control'}),
    'genero': forms.Select(attrs={'class': 'form-select'}),
    'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
}

LABELS = {
    'username': 'Nombre de usuario',
    'first_name': 'Nombre',
    'last_name': 'Apellidos',
    'email': 'Correo electrónico',
    'telefono': 'Teléfono',
    'genero': 'Género',
    'is_active': 'Cuenta activa',
}

DATOS_PERSONALES = ['first_name', 'last_name', 'email', 'telefono', 'genero']


class RegistroUsuarioBaseForm(UserCreationForm):
    """
    Base de los formularios de alta.

    Las subclases indican el tipo de usuario y crean su perfil en
    :meth:`_crear_perfil`.
    """

    #: Tipo que se asigna al usuario.
    tipo_usuario = None
    #: Valor de ``is_staff`` que se asigna al usuario.
    es_staff = False

    class Meta:
        model = Usuario
        fields = ['username', *DATOS_PERSONALES]
        widgets = WIDGETS
        labels = LABELS

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['first_name'].required = True
        self.fields['last_name'].required = True

    def _crear_perfil(self, usuario):
        """Crea el perfil del usuario. Lo define cada subclase."""
        raise NotImplementedError

    def save(self, commit=True):
        """
        Crea el usuario y su perfil en una única transacción.

        Args:
            commit (bool): Si es ``False``, no se guarda nada en la base de datos.

        Returns:
            Usuario: Usuario creado.
        """
        usuario = super().save(commit=False)
        usuario.tipo = self.tipo_usuario
        usuario.is_staff = self.es_staff
        if commit:
            with transaction.atomic():
                usuario.save()
                self._crear_perfil(usuario)
        return usuario


class RegistroSocioForm(RegistroUsuarioBaseForm):
    """Alta de un socio, por sí mismo o por un bibliotecario."""

    tipo_usuario = Usuario.TipoUsuario.SOCIO

    def _crear_perfil(self, usuario):
        Socio.objects.create(usuario=usuario)


class RegistroBibliotecarioForm(RegistroUsuarioBaseForm):
    """Alta de un bibliotecario por un administrador."""

    tipo_usuario = Usuario.TipoUsuario.BIBLIOTECARIO
    es_staff = True

    turno = forms.ChoiceField(
        choices=[('', '---------')] + list(Bibliotecario.Turno.choices),
        required=False,
        widget=forms.Select(attrs={'class': 'form-select'}),
        label='Turno',
        help_text='Turno habitual del bibliotecario (opcional).',
    )

    def _crear_perfil(self, usuario):
        Bibliotecario.objects.create(usuario=usuario, turno=self.cleaned_data['turno'])


class ConfiguracionCuentaForm(forms.ModelForm):
    """Datos personales que cada usuario puede cambiar en su propia cuenta."""

    class Meta:
        model = Usuario
        fields = DATOS_PERSONALES
        widgets = WIDGETS
        labels = LABELS


class UsuarioEditForm(ConfiguracionCuentaForm):
    """Edición de otro usuario por un bibliotecario o un administrador."""

    class Meta(ConfiguracionCuentaForm.Meta):
        fields = [*DATOS_PERSONALES, 'username', 'is_active']

    def clean_username(self):
        """Impide nombres de usuario que solo difieran en las mayúsculas."""
        username = self.cleaned_data['username']
        if Usuario.objects.filter(username__iexact=username).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('Ya existe otro usuario con este nombre de usuario.')
        return username


class ConfiguracionBibliotecarioForm(forms.ModelForm):
    """Datos laborales que un bibliotecario puede cambiar en su cuenta."""

    class Meta:
        model = Bibliotecario
        fields = ['turno']
        widgets = {'turno': forms.Select(attrs={'class': 'form-select'})}
        labels = {'turno': 'Turno'}
        help_texts = {'turno': 'Indica el turno habitual en el que trabajas.'}
