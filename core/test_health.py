"""Pruebas de /health/live/ y /health/ready/ para Railway y monitores."""
from unittest.mock import MagicMock, patch

from django.contrib.auth.models import User
from django.db.utils import OperationalError
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse

from core.middleware import DominioCanonicoMiddleware


def _cuerpo(respuesta):
    return respuesta.json()


def _texto(respuesta):
    return respuesta.content.decode('utf-8', errors='replace')


@override_settings(
    ALLOWED_HOSTS=[
        'testserver',
        '127.0.0.1',
        'localhost',
        'hardwarehouse.cl',
        'www.hardwarehouse.cl',
        'proyecto-hardwarehouse-production.up.railway.app',
        'healthcheck.railway.app',
    ],
    SITE_URL='https://hardwarehouse.cl',
    RAILWAY_PUBLIC_DOMAIN='proyecto-hardwarehouse-production.up.railway.app',
    SECURE_REDIRECT_EXEMPT=[r'^health/(live|ready)/$'],
)
class HealthEndpointsTests(TestCase):
    def test_live_responde_ok_sin_autenticacion(self):
        respuesta = self.client.get(reverse('health_live'))

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(_cuerpo(respuesta), {'status': 'ok'})
        self.assertEqual(respuesta['Cache-Control'], 'no-store')
        self.assertEqual(respuesta['Content-Type'].split(';')[0], 'application/json')

    def test_ready_responde_ok_con_postgresql(self):
        respuesta = self.client.get(reverse('health_ready'))

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(_cuerpo(respuesta), {'status': 'ok'})
        self.assertEqual(respuesta['Cache-Control'], 'no-store')

    def test_ready_devuelve_503_si_postgresql_falla(self):
        with patch('core.health.connections') as conexiones:
            conexion = MagicMock()
            conexiones.__getitem__.return_value = conexion
            cursor = MagicMock()
            conexion.cursor.return_value.__enter__.return_value = cursor
            cursor.execute.side_effect = OperationalError('simulated outage')

            respuesta = self.client.get(reverse('health_ready'))

        self.assertEqual(respuesta.status_code, 503)
        self.assertEqual(_cuerpo(respuesta), {'status': 'unavailable'})
        cuerpo = _texto(respuesta).lower()
        self.assertNotIn('password', cuerpo)
        self.assertNotIn('simulated outage', cuerpo)
        self.assertNotIn('traceback', cuerpo)
        self.assertNotIn('postgresql', cuerpo)
        self.assertNotIn('select 1', cuerpo)

    def test_live_sigue_ok_si_postgresql_falla(self):
        with patch('core.health.connections') as conexiones:
            conexion = MagicMock()
            conexiones.__getitem__.return_value = conexion
            conexion.ensure_connection.side_effect = OperationalError('simulated outage')

            live = self.client.get(reverse('health_live'))
            ready = self.client.get(reverse('health_ready'))

        self.assertEqual(live.status_code, 200)
        self.assertEqual(_cuerpo(live), {'status': 'ok'})
        self.assertEqual(ready.status_code, 503)
        self.assertEqual(_cuerpo(ready), {'status': 'unavailable'})

    def test_head_permitido_y_post_rechazado(self):
        for nombre in ('health_live', 'health_ready'):
            url = reverse(nombre)
            head = self.client.head(url)
            post = self.client.post(url)

            self.assertEqual(head.status_code, 200, nombre)
            self.assertEqual(head['Cache-Control'], 'no-store', nombre)
            self.assertEqual(post.status_code, 405, nombre)

    def test_no_modifica_datos(self):
        previos = User.objects.count()

        self.client.get(reverse('health_live'))
        self.client.get(reverse('health_ready'))

        self.assertEqual(User.objects.count(), previos)

    def test_host_railway_healthcheck_sin_redireccion_ni_400(self):
        with override_settings(SECURE_SSL_REDIRECT=True):
            for ruta in ('/health/live/', '/health/ready/'):
                respuesta = self.client.get(
                    ruta,
                    HTTP_HOST='healthcheck.railway.app',
                    follow=False,
                )
                self.assertEqual(respuesta.status_code, 200, ruta)
                self.assertNotIn(respuesta.status_code, (301, 302, 400))
                self.assertFalse(respuesta.has_header('Location'), ruta)
                self.assertEqual(_cuerpo(respuesta), {'status': 'ok'})

    def test_health_en_dominio_railway_no_pasa_al_apex(self):
        def pasar(_request):
            from django.http import HttpResponse
            return HttpResponse('ok')

        middleware = DominioCanonicoMiddleware(pasar)
        fabrica = RequestFactory()
        for ruta in ('/health/live/', '/health/ready/'):
            solicitud = fabrica.get(
                ruta,
                HTTP_HOST='proyecto-hardwarehouse-production.up.railway.app',
            )
            respuesta = middleware(solicitud)
            self.assertEqual(respuesta.status_code, 200, ruta)
            self.assertFalse(respuesta.has_header('Location'), ruta)

    def test_rutas_existentes_siguen_disponibles(self):
        contacto = self.client.get(reverse('core:contacto'))
        self.assertEqual(contacto.status_code, 200)
        self.assertContains(contacto, 'Contáctanos')
