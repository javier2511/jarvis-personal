import base64
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from services import tts_service as voz


class TestVoces(unittest.IsolatedAsyncioTestCase):
    async def test_realtime_mp3(self):
        with patch.object(voz, "AsyncOpenAI") as cliente:
            cliente.return_value.__aenter__.return_value = MagicMock()
            canal = cliente.return_value.__aenter__.return_value.realtime.connect.return_value.__aenter__.return_value
            canal.send = AsyncMock()
            canal.recv = AsyncMock(side_effect=[
                SimpleNamespace(type="session.created"),
                SimpleNamespace(type="response.output_audio.delta",delta=base64.b64encode(b"\0"*48000)),
                SimpleNamespace(type="response.output_audio_transcript.done",transcript="¡Probando la voz!"),
                SimpleNamespace(type="response.done",response=SimpleNamespace(status="completed")),
            ])
            perfil = voz.PerfilVoz(voz="ash",ritmo="pausado")
            motores = set()
            salida = await voz.TTSService().mp3("Probando la voz",perfil,motores,verificar=True)
            self.assertEqual(motores,{"realtime"})
            self.assertGreater(len(salida),5000)
            self.assertEqual(salida[0],255)
            opciones = canal.send.await_args_list[0].args[0]["session"]["audio"]["output"]
            self.assertEqual(opciones["voice"],"ash")
            self.assertEqual(opciones["format"]["rate"],24000)
            self.assertLess(opciones["speed"],1)
            respuesta = canal.send.await_args_list[1].args[0]["response"]
            self.assertEqual(respuesta["tools"],[])
            self.assertIn("Probando la voz", respuesta["input"][0]["content"][0]["text"])

    async def test_rechaza_saludo_repetido(self):
        with patch.object(voz, "AsyncOpenAI") as cliente:
            cliente.return_value.__aenter__.return_value = MagicMock()
            canal = cliente.return_value.__aenter__.return_value.realtime.connect.return_value.__aenter__.return_value
            canal.send = AsyncMock()
            canal.recv = AsyncMock(side_effect=[
                SimpleNamespace(type="response.output_audio.delta",delta=base64.b64encode(bytes(48000))),
                SimpleNamespace(type="response.output_audio_transcript.done",transcript="Hola. Hola, Javier."),
                SimpleNamespace(type="response.done",response=SimpleNamespace(status="completed")),
            ])
            with self.assertRaises(voz.LecturaDistinta):
                await voz.TTSService().mp3("Hola, Javier.",voz.PerfilVoz(),verificar=True)

    async def test_respaldo_antes_de_hablar(self):
        async def falla(*args):
            raise RuntimeError()
            yield b""

        async def respaldo(*args):
            yield b"pcm"

        with patch.object(voz,"realtime",falla), patch.object(voz,"compatibilidad",respaldo):
            datos = [bloque async for bloque in voz.TTSService().transmitir("Hola", voz.PerfilVoz())]
            self.assertEqual(datos,[b"pcm"])

    async def test_no_repetir_al_interrumpir(self):
        async def interrumpido(*args):
            yield b"primero"
            raise RuntimeError("corte")

        with patch.object(voz,"realtime",interrumpido), patch.object(voz,"compatibilidad") as alterno:
            datos = []
            with self.assertRaises(RuntimeError):
                async for bloque in voz.TTSService().transmitir("Hola",voz.PerfilVoz()):
                    datos.append(bloque)
            alterno.assert_not_called()
            self.assertEqual(datos,[b"primero"])
