import asyncio
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import Mock, patch

from services import daily_service as diario
from services import push_service as push
from services.alert_service import Avisos, CDMX


class DiarioTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.s = Avisos(Path(temp.name)/"db")
        self.now = datetime(2026, 6, 7, 7, tzinfo=CDMX)  # domingo
        self.r = Mock()
        self.r.buenos_dias.return_value = {"texto":"Buenos días", "acciones":[{"modulo":"spotify"}]}
        self.r.calendar.agenda.return_value = {"eventos":[{"titulo":"Reunión"}]}
        self.r.gmail._buscar.return_value = [{"asunto":"Viaje","prioridad":"importante","cuerpo":"privado"},
                                            {"asunto":"Pago","prioridad":"urgente"}]
        self.r.whoop.resumen_hoy.return_value = {
            "recovery":84, "recovery_created_at":"2026-06-07T08:00:00Z",
            "strain":12.2, "cycle_updated_at":"2026-06-08T02:00:00Z",
            "sleep_hours":6.5, "sleep_end":"2026-06-07T11:00:00Z"}
        self.r.weather.resumen_noche.return_value = "Hay 22 grados."
        for modulo in ["services.alert_service", "services.daily_service", "services.push_service"]:
            self.enterContext(patch(modulo+".local",side_effect=lambda:self.now))
        self.enterContext(patch.object(diario,"almacen",return_value=self.s))
        self.enterContext(patch.object(diario,"_generando",asyncio.Lock()))
        self.voz = self.enterContext(patch.object(diario.TTSService,"mp3",return_value=b"mp3"))

    async def test_preparacion_unica_ambos_horarios_sin_acciones(self):
        await diario.preparar(self.r,self.now)
        self.r.buenos_dias.assert_not_called()
        diario.configurar(True,True)
        for hora,turno in [(7,"manana"),(22,"noche")]:
            cita = self.now.replace(hour=hora)
            self.now = cita-timedelta(minutes=4)
            await asyncio.gather(*(diario.preparar(self.r,self.now) for i in range(3)))
            clave = turno+"-2026-06-07"
            self.assertIsNone(diario.audio_guardado(clave,self.now))
            diario.publicar(self.now)
            self.assertNotIn(clave,[a["clave"] for a in self.s.bandeja()["avisos"]])
            self.now = cita
            diario.publicar(self.now)
            diario.publicar(self.now)
            self.assertEqual(diario.audio_guardado(clave,self.now),b"mp3")
            self.assertEqual([a["clave"] for a in self.s.bandeja()["avisos"]].count(clave),1)
        self.assertEqual(self.voz.await_count,2)
        self.r.buenos_dias.assert_called_once()
        self.assertEqual(self.voz.await_args_list[0].args,("Buenos días",))
        self.now += timedelta(days=1)
        diario.publicar(self.now)
        self.assertIsNone(diario.audio_guardado("noche-2026-06-07",self.now))
        self.assertEqual(self.s.bandeja()["avisos"],[])

    def test_noche_solo_titulos_y_hoy_local(self):
        texto = diario.buenas_noches(self.r,self.now.replace(hour=22))
        for parte in ["Reunión","84","12,2","6 horas y 30","22 grados","Viaje","Pago"]:
            self.assertIn(parte,texto)
        self.assertLess(texto.index("Pago"),texto.index("Viaje"))
        self.assertNotIn("privado",texto)
        self.assertTrue(self.r.gmail._buscar.call_args.kwargs["encabezados"])
        inicio = int(self.now.replace(hour=0).timestamp())-1
        self.assertIn(f"after:{inicio}",self.r.gmail._buscar.call_args.args[0])
        self.r.calendar.agenda.side_effect=RuntimeError("dato privado")
        texto=diario.buenas_noches(self.r,self.now+timedelta(days=1))
        self.assertIn("Calendar",texto)
        self.assertIn("22 grados",texto)
        self.assertNotIn("privado",texto)
        self.assertNotIn("84",texto)

    async def test_atajo_ventana_revocacion_y_pausa(self):
        diario.configurar(True,True)
        k=diario.clave(True)
        with self.assertRaises(PermissionError):
            await diario.atajo("erronea",self.r)
        self.assertEqual(await diario.atajo(k,self.r),b"mp3")
        self.assertIsNotNone(diario.estado()["ultimo"])
        self.now+=timedelta(hours=1)
        self.assertIsNone(await diario.atajo(k,self.r))
        self.now=self.now.replace(hour=22)
        diario.configurar(True,False)
        self.assertEqual(await diario.atajo(k,self.r),b"")
        diario.clave(False)
        with self.assertRaises(PermissionError):
            await diario.atajo(k,self.r)

    async def test_aviso_nocturno_respeta_silencio_de_otros(self):
        self.now=self.now.replace(hour=22)
        diario.configurar(False,True)
        with self.s.db() as db:
            db.execute("INSERT INTO dispositivos VALUES('prueba','{}')")
            self.s.emitir(db,"privado","pendiente","otro","detalle",self.now,self.now+timedelta(hours=1))
        await diario.preparar(self.r,self.now)
        diario.publicar(self.now)
        with patch.object(push,"enviar",return_value="ok") as enviar:
            push.entregar(self.s)
            enviar.assert_called_once()
        with self.s.db() as db:
            self.assertEqual([r[0] for r in db.execute("SELECT tipo FROM avisos JOIN cola ON avisos.id=cola.aviso")],["pendiente"])

    async def test_reintento_de_audio_conserva_texto(self):
        diario.configurar(True,False)
        self.voz.side_effect=[RuntimeError(),b"mp3"]
        with self.assertRaises(RuntimeError):
            await diario.preparar(self.r,self.now)
        diario.publicar(self.now)
        self.assertEqual(self.s.bandeja()["avisos"][0]["texto"],"Buenos días")
        await diario.preparar(self.r,self.now+timedelta(minutes=2))
        self.r.buenos_dias.assert_called_once()
        self.assertEqual(diario.audio_guardado("manana-2026-06-07",self.now),b"mp3")
