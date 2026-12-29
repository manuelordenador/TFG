"""Vistas generales, que no pertenecen a ninguna aplicación concreta."""

from django.shortcuts import render
from django.http import JsonResponse

def home(request):
    """
    Muestra la página de inicio. Es pública.

    Args:
        request (HttpRequest): Petición recibida.

    Returns:
        HttpResponse: Plantilla ``home.html``.
    """
    return render(request, 'home.html', {})

def health(request):
    """
    Indica que la aplicación responde. Es pública.

    La consulta el *healthcheck* de Docker en producción. No comprueba la
    conexión con la base de datos.

    Args:
        request (HttpRequest): Petición recibida.

    Returns:
        JsonResponse: ``{"status": "ok"}`` con código 200.
    """
    return JsonResponse({'status': 'ok'})