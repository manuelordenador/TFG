"""
Modelos del catálogo: obras y sus tipos, ejemplares, autores y clasificación.

:class:`Obra` tiene tabla propia y de ella heredan :class:`Libro`, :class:`Revista`,
:class:`Periodico` y :class:`Grabacion` (herencia multitabla). :class:`Materia` y
:class:`Genero` comparten la jerarquía definida en :class:`Categoria`.
"""

from datetime import timedelta

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models
from django.utils import timezone

#: Días que deben pasar desde la publicación de una revista para poder prestarla.
DIAS_NOVEDAD_REVISTA = 30

# Los códigos se guardan sin guiones. Solo se comprueba su formato, no el dígito de
# control, para admitir los códigos que se imprimieron con erratas.
validar_isbn = RegexValidator(
    r'^(\d{9}[\dX]|\d{13})$',
    'El ISBN debe tener 10 o 13 cifras (el de 10 puede acabar en X).',
)
validar_issn = RegexValidator(
    r'^\d{7}[\dX]$', 'El ISSN debe tener 8 cifras (la última puede ser una X).'
)
validar_ean = RegexValidator(r'^\d{13}$', 'El EAN debe tener 13 cifras.')


class Autor(models.Model):
    """
    Autor de una o varias obras.

    Las obras sin autor conocido se asignan al autor «Anónimo», que crea una
    migración.
    """

    idAutor = models.AutoField(primary_key=True)
    nombre = models.CharField(max_length=50)
    apellidos = models.CharField(max_length=255, null=True, blank=True)

    class Meta:
        verbose_name_plural = 'autores'

    def __str__(self):
        return f"{self.nombre} {self.apellidos or ''}".strip()


class Obra(models.Model):
    """
    Datos comunes a cualquier obra del catálogo.

    No es una clase abstracta porque los ejemplares y los autores se relacionan con
    ella sea cual sea su tipo. Las obras se crean siempre a través de una subclase.
    """

    #: Valor de ``tipo`` que asigna cada subclase al guardarse.
    TIPO = None

    TIPO_OBRA = [
        ('LIBRO', 'Libro'),
        ('REVISTA', 'Revista'),
        ('PERIODICO', 'Periódico'),
        ('GRABACION', 'Grabación'),
    ]

    idObra = models.AutoField(primary_key=True)
    titulo = models.CharField('título', max_length=255)
    autor = models.ManyToManyField(Autor, related_name='obras', verbose_name='autores')
    fechaPublicacion = models.DateField('fecha de publicación', null=True, blank=True)
    signatura = models.CharField(
        max_length=50,
        unique=True,
        error_messages={'unique': 'Ya existe una obra con esta signatura.'},
    )
    #: Discriminador. No se puede editar: lo fija la subclase.
    tipo = models.CharField(max_length=20, choices=TIPO_OBRA, editable=False)

    def __str__(self):
        return f"{self.titulo} ({self.get_tipo_display()})"

    def save(self, *args, **kwargs):
        """Guarda la obra con el tipo que corresponde a su clase."""
        if self.TIPO:
            self.tipo = self.TIPO
        super().save(*args, **kwargs)

    def get_autores_display(self):
        """Devuelve los tres primeros autores separados por comas."""
        autores = list(self.autor.all())[:3]
        return ', '.join(str(autor) for autor in autores) or 'Autor desconocido'

    def puede_prestarse(self):
        """
        Comprueba si la obra puede prestarse según su tipo y su fecha.

        Los periódicos no se prestan, y las revistas solo cuando han pasado
        :data:`DIAS_NOVEDAD_REVISTA` días desde su publicación.

        Returns:
            tuple[bool, str | None]: Si puede prestarse y, si no, el motivo.
        """
        if self.tipo == 'PERIODICO':
            return False, 'Los periódicos no pueden prestarse.'

        if self.tipo == 'REVISTA':
            if not self.fechaPublicacion:
                return False, 'La revista no tiene fecha de publicación registrada.'
            dias = (timezone.localdate() - self.fechaPublicacion).days
            if dias < 0:
                return False, 'La revista todavía no se ha publicado.'
            if dias < DIAS_NOVEDAD_REVISTA:
                return False, (
                    f'La revista se publicó hace {dias} día(s) '
                    f'(mínimo {DIAS_NOVEDAD_REVISTA}).'
                )

        return True, None


class Editorial(models.Model):
    """Editorial de uno o varios libros."""

    identificador = models.AutoField(primary_key=True)
    nombre = models.CharField(max_length=50)

    class Meta:
        verbose_name_plural = 'editoriales'

    def __str__(self):
        return self.nombre


class Productora(models.Model):
    """Productora o sello de una o varias grabaciones."""

    identificador = models.AutoField(primary_key=True)
    nombre = models.CharField(max_length=50)

    def __str__(self):
        return self.nombre


class Categoria(models.Model):
    """
    Clasificación jerárquica: cada categoría puede depender de otra superior.

    Es una clase abstracta, sin tabla propia. El nombre no puede repetirse dentro de
    la misma categoría superior.
    """

    nombre = models.CharField(max_length=50)
    #: Categoría superior. Está vacía en las categorías raíz.
    idSuper = models.ForeignKey(
        'self',
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='hijos',
        db_column='idSuper',
    )

    class Meta:
        abstract = True
        ordering = ['nombre']
        constraints = [
            models.UniqueConstraint(
                fields=['nombre'],
                condition=models.Q(idSuper__isnull=True),
                name='unique_root_%(class)s_name',
            ),
            models.UniqueConstraint(
                fields=['idSuper', 'nombre'],
                condition=models.Q(idSuper__isnull=False),
                name='unique_child_%(class)s_name',
            ),
        ]

    def __str__(self):
        return self.ruta

    def clean(self):
        """
        Impide que la categoría dependa de sí misma o de una de sus descendientes.

        Raises:
            ValidationError: Si se formaría un ciclo.
        """
        super().clean()
        padre = self.idSuper
        while padre is not None:
            if padre.pk == self.pk:
                raise ValidationError({
                    'idSuper': 'La categoría no puede ser padre de sí misma ni de uno de sus ancestros.'
                })
            padre = padre.idSuper

    def save(self, *args, **kwargs):
        """Valida la categoría antes de guardarla, también fuera de los formularios."""
        self.full_clean()
        super().save(*args, **kwargs)

    @property
    def ruta(self):
        """str: Ruta completa desde la raíz, p. ej. ``Novela > Histórica > Terror``."""
        nombres = []
        nodo = self
        while nodo is not None:
            nombres.append(nodo.nombre)
            nodo = nodo.idSuper
        return ' > '.join(reversed(nombres))

    def ids_con_descendientes(self):
        """
        Busca las categorías que dependen de esta, en cualquier nivel.

        Returns:
            list[int]: Identificadores de la propia categoría y sus descendientes.
        """
        ids = nivel = [self.pk]
        while nivel:
            nivel = list(
                type(self).objects.filter(idSuper__in=nivel).values_list('pk', flat=True)
            )
            ids = ids + nivel
        return ids


class Materia(Categoria):
    """Materia de un libro o una revista."""

    class Meta(Categoria.Meta):
        verbose_name_plural = 'Materias'


class Genero(Categoria):
    """Género de una grabación."""

    class Meta(Categoria.Meta):
        verbose_name = 'género'
        verbose_name_plural = 'Géneros'


class Libro(Obra):
    """Libro. Su editorial es obligatoria y no puede borrarse mientras tenga libros."""

    TIPO = 'LIBRO'

    isbn = models.CharField(
        'ISBN',
        max_length=13,
        unique=True,
        validators=[validar_isbn],
        error_messages={'unique': 'Ya existe un libro con este ISBN.'},
    )
    editorial = models.ForeignKey(Editorial, on_delete=models.PROTECT, related_name='libros')
    materia = models.ForeignKey(
        Materia, on_delete=models.SET_NULL, null=True, blank=True, related_name='libros'
    )
    coleccion = models.CharField('colección', max_length=255, null=True, blank=True)

    def __str__(self):
        return f"{self.titulo} (ISBN: {self.isbn})"


class Revista(Obra):
    """
    Número concreto de una revista.

    El ISSN identifica a la publicación y es el mismo en todos sus números, por lo que
    solo es única la combinación de ISSN, volumen y número.
    """

    TIPO = 'REVISTA'

    issn = models.CharField('ISSN', max_length=8, validators=[validar_issn])
    numero = models.PositiveIntegerField('número', null=True, blank=True)
    volumen = models.PositiveIntegerField(null=True, blank=True)
    temporada = models.CharField(max_length=50, null=True, blank=True)
    periodicidad = models.CharField(max_length=50, null=True, blank=True)
    materia = models.ForeignKey(
        Materia, on_delete=models.SET_NULL, null=True, blank=True, related_name='revistas'
    )

    class Meta:
        constraints = [
            # Con nulls_distinct=False, dos valores vacíos cuentan como iguales
            models.UniqueConstraint(
                fields=['issn', 'volumen', 'numero'],
                nulls_distinct=False,
                name='unique_revista_numero',
                violation_error_message=(
                    'Ya existe una revista con este ISSN, volumen y número.'
                ),
            ),
        ]

    def __str__(self):
        return self.titulo if self.numero is None else f"{self.titulo} - Nº{self.numero}"


class Periodico(Obra):
    """
    Número concreto de un periódico.

    Como en las revistas, el ISSN se repite: es única la combinación de ISSN, número y
    edición.
    """

    TIPO = 'PERIODICO'

    issn = models.CharField('ISSN', max_length=8, validators=[validar_issn])
    numero = models.PositiveIntegerField('número', null=True, blank=True)
    #: Edición geográfica o temporal, p. ej. «Nacional».
    edicion = models.CharField('edición', max_length=50, null=True, blank=True)
    periodicidad = models.CharField(max_length=50)
    director = models.CharField(max_length=100, blank=True)

    class Meta:
        verbose_name = 'periódico'
        constraints = [
            models.UniqueConstraint(
                fields=['issn', 'numero', 'edicion'],
                nulls_distinct=False,
                name='unique_periodico_numero',
                violation_error_message=(
                    'Ya existe un periódico con este ISSN, número y edición.'
                ),
            ),
        ]

    def __str__(self):
        return self.titulo if self.numero is None else f"{self.titulo} - Nº{self.numero}"


class Grabacion(Obra):
    """Grabación sonora o audiovisual en un soporte físico."""

    TIPO = 'GRABACION'

    ean = models.CharField(
        'EAN',
        max_length=13,
        unique=True,
        validators=[validar_ean],
        error_messages={'unique': 'Ya existe una grabación con este EAN.'},
    )
    soporte = models.CharField(max_length=20, choices=[
        ('CD', 'CD'),
        ('DVD', 'DVD'),
        ('BLURAY', 'Blu-ray'),
        ('VINILO', 'Vinilo'),
        ('CASETE', 'Casete'),
        ('VHS', 'VHS')
    ])
    duracion = models.DurationField(
        'duración',
        validators=[MinValueValidator(
            timedelta(seconds=1), 'La duración debe ser mayor que cero.'
        )],
    )
    productora = models.ForeignKey(
        Productora, on_delete=models.SET_NULL, null=True, blank=True, related_name='grabaciones'
    )
    genero = models.ForeignKey(
        Genero,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='grabaciones',
        verbose_name='género',
    )

    class Meta:
        verbose_name = 'grabación'
        verbose_name_plural = 'grabaciones'

    def __str__(self):
        return f"{self.titulo} ({self.get_soporte_display()})"


class Ejemplar(models.Model):
    """Copia física de una obra. Es lo que se presta a los socios."""

    idEjemplar = models.AutoField(primary_key=True)
    obra = models.ForeignKey(Obra, on_delete=models.CASCADE, related_name='ejemplares')

    class Meta:
        verbose_name_plural = 'ejemplares'

    def __str__(self):
        return f"Ejemplar #{self.idEjemplar} - {self.obra.titulo}"

    @property
    def prestamo_activo(self):
        """
        Prestamo | None: Préstamo sin devolver, si lo hay.

        Recorre ``prestamos.all()`` para aprovechar ``prefetch_related`` en los
        listados.
        """
        return next((p for p in self.prestamos.all() if p.fechaDevolucion is None), None)

    @property
    def estado(self):
        """str: ``PRESTADO`` o ``DISPONIBLE``. Se calcula, no se guarda."""
        return 'PRESTADO' if self.prestamo_activo else 'DISPONIBLE'
