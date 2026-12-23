import base64
import secrets
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import Mock, patch

from services import push_service as push
from services.alert_service import Ajustes, Avisos, CDMX, recomendacion
from services.task_commands import extraer


class TestAvisos(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "test.sqlite3"
        self.s = Avisos(self.path)
        self.now = datetime(2026, 6, 1, 7, 0, tzinfo=CDMX)
        self.rutina = Mock()
        self.rutina.traffic.calcular_ruta.return_value = {"duracion_segundos": 2050}
        self.registro = {"score_state": "SCORED", "created_at": "2026-06-01T12:00:00Z",
                         "score": {"recovery_score": 86}}
        self.rutina.whoop.recovery_actual.return_value = self.registro
        for modulo in ["services.alert_service", "services.push_service"]:
            reloj = patch(modulo + ".local", side_effect=lambda: self.now)
            reloj.start()
            self.addCleanup(reloj.stop)

    def test_horas(self):
        for orden, delta in [("en 15 minutos llamar", 15), ("llamar en una hora", 60),
                             ("hoy a las 8:15 llamar", 75), ("mañana a la 1 pm llamar", 1800),
                             ("llamar a las 9 de la noche", 840), ("llamar mañana a las 9", 1560),
                             ("en diez minutos llamar", 10), ("mañana a las nueve y media llamar", 1590)]:
            self.assertEqual(extraer(orden, self.now), ("llamar", self.now+timedelta(minutes=delta)))
        for orden in ["el viernes a las 9 salir", "a las 26 llamar", "mañana llamar", "en 10 minutos",
                      "en 1 hora llamar en 20 minutos", "el 15 de diciembre a las 9 correr"]:
            with self.assertRaises(ValueError):
                extraer(orden, self.now)

    def test_tareas(self):
        with self.assertRaises(ValueError):
            self.s.crear("Pasado", self.now)
        self.s.crear("Sin plazo")
        tarea = self.s.crear("Llamar", self.now+timedelta(minutes=1))
        self.s.revisar_pendientes(self.now)
        self.assertFalse(self.s.bandeja()["avisos"])
        self.now += timedelta(minutes=1)
        for _ in range(2):
            Avisos(self.path).revisar_pendientes(self.now)
        alerta, = self.s.bandeja()["avisos"]
        self.assertEqual(alerta["titulo"], "Llamar")
        self.s.leer(alerta["id"])
        self.s.revisar_pendientes(self.now)
        self.assertTrue(self.s.bandeja()["avisos"][0]["leido"])
        self.assertTrue(self.s.cambiar(tarea, "posponer"))
        self.assertFalse(self.s.bandeja()["avisos"])
        self.now += timedelta(minutes=15)
        self.s.revisar_pendientes(self.now)
        self.assertEqual(len(self.s.bandeja()["avisos"]), 1)
        self.s.cambiar(tarea, "completar")
        self.assertFalse(self.s.bandeja()["avisos"])
        self.s.cambiar(tarea, "reabrir")
        self.assertIsNone(self.s.pendientes()[0]["vence"])
        self.s.cambiar(tarea, "eliminar")
        self.assertEqual(len(self.s.pendientes()), 1)

    def test_fuentes_inactivas(self):
        for fuente in ("trafico", "recuperacion"):
            self.s.revisar_fuente(fuente, self.rutina, self.now+timedelta(hours=1))
        self.assertFalse(self.rutina.mock_calls)

    def test_trafico(self):
        self.s.configurar(Ajustes(trafico=True))
        for minutos in [-1, 0, 1, 14, 54, 65, 66, 90, 120, 5*1440+65]:
            self.s.revisar_fuente("trafico", self.rutina, self.now+timedelta(minutes=minutos))
        self.assertEqual(self.rutina.traffic.calcular_ruta.call_count, 3)
        aviso, = self.s.bandeja()["avisos"]
        self.assertEqual(aviso["titulo"], "Sal a las 08:15")
        self.s.configurar(Ajustes())
        self.assertFalse(self.s.bandeja()["avisos"])

    def test_whoop(self):
        for valor, palabra in [(33, "descanso"), (34, "movilidad"), (66, "movilidad"), (67, "habitual")]:
            self.registro["score"]["recovery_score"] = valor
            self.assertIn(palabra, recomendacion(self.registro, self.now)[1])
        for marca in ["2026-06-01T04:00:00Z", "2026-06-01T15:00:00Z", "mal"]:
            self.assertIsNone(recomendacion({**self.registro,"created_at":marca}, self.now))
        self.s.configurar(Ajustes(recuperacion=True))
        self.rutina.whoop.recovery_actual.side_effect = [None, self.registro]
        for minutos in [0, 60, 62, 107, 190]:
            self.s.revisar_fuente("recuperacion", self.rutina, self.now+timedelta(minutes=minutos))
        self.assertEqual(self.rutina.whoop.recovery_actual.call_count, 2)
        self.assertEqual(len(self.s.bandeja()["avisos"]), 1)

    def dispositivo(self):
        otro = Avisos(self.path.parent / "otro.sqlite3")
        return push.registrar(self.s, "https://web.push.apple.com/ABC", push.publica(otro),
                              base64.urlsafe_b64encode(secrets.token_bytes(16)).decode().rstrip("="))

    def test_push(self):
        key = push.publica(self.s)
        self.assertEqual(key, push.publica(Avisos(self.path)))
        for url in ["https://web.push.apple.com.ejemplo.org/prueba", "http://fcm.googleapis.com/x",
                    "https://localhost/x", "https://web.push.apple.com@otro.com/x"]:
            with self.assertRaises(ValueError):
                push.registrar(self.s, url, key, "a"*22)
        self.dispositivo()
        self.now = self.now.replace(hour=6)
        for i in range(2):
            self.s.crear("Privado", self.now+timedelta(minutes=i+1))
        self.now += timedelta(minutes=5)
        self.s.revisar_pendientes(self.now)
        with patch.object(push.SinRedireccion, "post") as post:
            post.return_value.status_code = 201
            push.entregar(self.s)
            post.assert_not_called()
            self.now = self.now.replace(hour=7)
            push.entregar(self.s)
            push.entregar(self.s)
            post.assert_called_once()
            self.assertNotIn(b"Privado", post.call_args.kwargs["data"])
            self.assertIn("authorization", post.call_args.kwargs["headers"])

    def test_reintentos(self):
        self.dispositivo()
        self.s.crear("Enviar", self.now+timedelta(minutes=1))
        self.now += timedelta(minutes=2)
        self.s.revisar_pendientes(self.now)
        with patch.object(push, "enviar", side_effect=["error","caducado"]) as envio:
            push.entregar(self.s)
            push.entregar(self.s)
            self.assertEqual(envio.call_count, 1)
            self.now += timedelta(minutes=3)
            push.entregar(self.s)
            self.assertFalse(self.s.bandeja()["dispositivos"])
