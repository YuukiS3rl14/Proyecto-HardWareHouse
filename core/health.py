"""Comprobaciones de disponibilidad para Railway y monitores externos."""
import logging

from django.db import connections
from django.db.utils import DatabaseError, InterfaceError
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

logger = logging.getLogger(__name__)

_CACHE_HEADERS = {'Cache-Control': 'no-store'}


def _json(payload, status=200):
    return JsonResponse(payload, status=status, headers=_CACHE_HEADERS)


@csrf_exempt
@require_http_methods(['GET', 'HEAD'])
def health_live(request):
    """Confirma que el proceso Django responde, sin tocar PostgreSQL."""
    return _json({'status': 'ok'})


@csrf_exempt
@require_http_methods(['GET', 'HEAD'])
def health_ready(request):
    """Confirma que la base de datos predeterminada acepta consultas."""
    try:
        conexion = connections['default']
        conexion.ensure_connection()
        with conexion.cursor() as cursor:
            cursor.execute('SELECT 1')
            cursor.fetchone()
    except (DatabaseError, InterfaceError):
        logger.warning('health_ready: PostgreSQL no disponible', exc_info=False)
        return _json({'status': 'unavailable'}, status=503)
    return _json({'status': 'ok'})
