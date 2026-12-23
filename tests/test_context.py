import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import Mock, patch

from services.alert_service import Ajustes, Avisos, CDMX
from services.context_service import Bloque, calcular, cambios_agenda, intencion, responder, ventana


class TestContexto(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 6, 1, 8, 0, tzinfo=CDMX)
        self.agenda = {"fecha": "2026-06-01", "eventos": []}
        self.lecturas = {"agenda": self.agenda}
        self.tareas = []

    def hora(self, minutos):
        return self.now + timedelta(minutes=minutos)

    def reunion(self, inicio=15, fin=45):
        self.agenda["eventos"].append({"inicio": self.hora(inicio).isoformat(), "fin": self.hora(fin).isoformat(),
                                       "titulo": "Reunión"})

    def tarea(self, minutos=30, hecha=0):
        self.tareas.append({"id": "a", "vence": int(self.hora(minutos).timestamp()), "titulo": "Informe", "hecha": hecha})

    def plan(self, ruta=None):
        return calcular(self.now, self.lecturas, self.tareas, ruta, bool(ruta))

    def test_frases(self):
        for frase, tipo in [("Jarvis, ¿qué hago ahora?", "prioridad"), ("¿Qué sigue?", "prioridad"),
                            ("Organiza mi día", "prioridad"), ("¿Cuándo tengo un hueco?", "hueco"),
                            ("¿Se me empalma algo?", "cruces"), ("Crea una reunión", None),
                            ("¿Qué pendientes tengo?", None), ("Recuérdame qué hago ahora en 30 minutos", None)]:
            self.assertEqual(intencion(frase), tipo)

    def test_coincidencia_y_sugerencia(self):
        self.reunion()
        self.tarea()
        plan = self.plan()
        self.assertEqual(plan["total_cruces"], 1)
        item = plan["prioridad"]
        self.assertIn("Informe", item["motivo"])
        self.assertIn("Reunión", item["motivo"])
        self.assertEqual(item["adelantar"]["hora"], "08:05")
        self.assertEqual(plan["hueco"]["titulo"], "08:45 – 09:10")
        self.assertIn("08:30", responder(plan, "cruces")["texto_voz"])
        self.reunion(-10, 8)
        self.assertNotIn("adelantar", self.plan()["prioridad"])

    def test_limites(self):
        self.reunion()
        self.tarea(45)
        self.tarea(23, 1)
        self.assertEqual(self.plan()["total_cruces"], 0)
        self.tarea(15)
        self.assertEqual(self.plan()["total_cruces"], 1)

    def test_solapamiento_y_fin_de_dia(self):
        self.reunion(-15, 20)
        self.reunion(5, 30)
        self.reunion(30, 60)
        plan = self.plan()
        self.assertEqual(plan["total_cruces"], 1)
        self.assertEqual(plan["hueco"]["titulo"], "09:00 – 09:25")
        self.assertIsNone(ventana(self.now.replace(hour=23, minute=48), [], 25))

    def test_trayecto_manda_y_ocupa_espacio(self):
        self.reunion(20, 47)
        self.tarea(12)
        trayecto = Bloque(self.hora(8), self.hora(60), "Trayecto al trabajo", "trafico")
        plan = self.plan(trayecto)
        self.assertEqual(plan["prioridad"]["tipo"], "trafico")
        self.assertEqual(plan["total_cruces"], 2)
        self.assertEqual(plan["hueco"]["titulo"], "09:00 – 09:25")

    def test_correo_y_recuperacion(self):
        self.lecturas["salud"] = 0
        self.assertEqual(self.plan()["prioridad"]["tipo"], "salud")
        self.lecturas["correo"] = {"urgentes": 1, "importantes": 2, "revisados": 8, "asunto":"privado"}
        plan = self.plan()
        self.assertEqual(plan["prioridad"]["tipo"], "correo")
        self.assertEqual(plan["hueco"]["titulo"], "08:00 – 08:15")
        self.assertNotIn("privado", str(plan))
        self.tarea(-3)
        self.assertEqual(self.plan()["prioridad"]["tipo"], "pendientes")

    def test_agenda_ausente_o_parcial(self):
        self.lecturas.clear()
        self.assertFalse(self.plan()["agenda_completa"])
        self.lecturas["agenda"] = self.agenda
        self.agenda["eventos"] = [{"titulo": "Día completo", "inicio": None, "fin": None}]
        self.assertTrue(self.plan()["agenda_completa"])
        self.agenda["eventos"] *= 20
        self.assertFalse(self.plan()["agenda_completa"])
        self.agenda["fecha"] = "2026-06-02"
        self.assertEqual(self.plan()["hueco"]["titulo"], "Sin bloque confirmado")

    def test_alerta_opcional_unica_y_reprogramacion(self):
        with tempfile.TemporaryDirectory() as tmp, patch("services.alert_service.local", return_value=self.now):
            self.reunion()
            calendario = Mock()
            calendario.agenda.return_value = self.agenda
            db = Avisos(Path(tmp)/"avisos.sqlite3")
            clave = db.crear("Informe", self.hora(30))
            cambios_agenda(db, calendario, self.now)
            calendario.agenda.assert_not_called()
            db.configurar(Ajustes(cruces=True))
            for _ in range(2):
                cambios_agenda(db, calendario, self.now)
            aviso, = db.bandeja()["avisos"]
            self.assertEqual(aviso["tipo"], "cruces")
            self.assertFalse(db.adelantar(clave, 0, 0))
            vence = int(self.hora(30).timestamp())
            nueva = int(self.hora(5).timestamp())
            self.assertTrue(db.adelantar(clave, vence, nueva))
            self.assertFalse(db.adelantar(clave, vence, nueva))
            self.assertEqual(db.bandeja()["avisos"], [])
            cambios_agenda(db, calendario, self.now)
            self.assertFalse(db.bandeja()["avisos"])

    def test_trafico_reutiliza_estimacion_y_descarta_cambios(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Avisos(Path(tmp)/"avisos.sqlite3")
            rutina = Mock()
            rutina.traffic.calcular_ruta.return_value = {"duracion_segundos": 1800}
            db.configurar(Ajustes(trafico=True))
            db.revisar_fuente("trafico", rutina, self.now)
            self.assertEqual(db.trayecto(self.now), (True, (self.hora(20), self.hora(60))))
            self.assertEqual(db.trayecto(self.hora(60)), (True, None))
            db.configurar(Ajustes(trafico=True, margen=15))
            self.assertEqual(db.trayecto(self.now), (True, None))
            rutina.traffic.calcular_ruta.assert_called_once()
