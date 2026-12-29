"""Búsqueda por texto común a todas las aplicaciones."""

from django.db.models import Q


def coincide(texto, *campos):
    """
    Construye una búsqueda por palabras, sin distinguir mayúsculas ni tildes.

    Cada palabra debe aparecer en alguno de los campos. Así, «Gabriel García»
    encuentra a la persona aunque el nombre y los apellidos se guarden por separado.

    Args:
        texto (str): Texto escrito por el usuario.
        *campos (str): Campos en los que buscar.

    Returns:
        Q: Condición para ``filter()``.
    """
    condicion = Q()
    for palabra in texto.split():
        en_algun_campo = Q()
        for campo in campos:
            en_algun_campo |= Q(**{f'{campo}__unaccent__icontains': palabra})
        condicion &= en_algun_campo
    return condicion
