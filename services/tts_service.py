import os
from openai import AsyncOpenAI, OpenAI


VOZ = {
    "model": "gpt-4o-mini-tts",
    "voice": "onyx",
    "speed": 1.18,
    "instructions": """Habla en español mexicano natural.

Tu personalidad es la de Jarvis:
inteligente, elegante, tranquilo y seguro.

Habla a un ritmo ágil y conversacional,
aproximadamente un 18 por ciento más rápido
que una conversación normal.

Usa pausas cortas.
Evita pausas dramáticas.
No suenes como locutor, narrador ni robot.
No alargues las palabras.
Pronuncia con claridad y naturalidad.
Sé cálido, directo y ligeramente sofisticado.""",
}


class TTSService:
    def __init__(self):
        self.client = OpenAI()

    def generar_audio(self, texto, archivo):
        respuesta = self.client.audio.speech.create(input=texto, **VOZ)
        respuesta.write_to_file(archivo)

    async def transmitir(self, texto):
        """PCM mono de 24 kHz. Cerrar la respuesta de origen si el oyente interrumpe."""
        async with AsyncOpenAI(timeout=35, max_retries=0) as cliente:
            async with cliente.audio.speech.with_streaming_response.create(
                **VOZ, input=texto, response_format="pcm"
            ) as respuesta:
                async for bloque in respuesta.iter_bytes(chunk_size=4096):
                    yield bloque

    def hablar(self, texto):
        # Este método solo se utiliza en la versión local de PC.
        archivo = "jarvis_voice.mp3"
        self.generar_audio(texto, archivo)

        try:
            from playsound import playsound
            playsound(archivo)
        finally:
            if os.path.exists(archivo):
                os.remove(archivo)