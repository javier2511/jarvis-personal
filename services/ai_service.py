from session import obtener_contexto
from services.preference_service import estilo, musica_preferida, normalizar, orden_personal
from services.mail_commands import orden_correo
from brain import interpretar_comando
from services.memory_service import MemoryService


ACCESOS = {
    "buenas noches": ("routine", "buenas_noches"),
    "jarvis buenas noches": ("routine", "buenas_noches"),
    "resumen de mi dia": ("routine", "buenas_noches"),
    "dame un resumen de mi dia": ("routine", "buenas_noches"),
    "que tengo en mi agenda hoy": ("calendar", "eventos_hoy"),
    "como amaneci segun whoop": ("whoop", "resumen_hoy"),
    "que esta sonando en spotify": ("spotify", "cancion_actual"),
    "reanuda mi musica en spotify": ("spotify", "reanudar"),
    "pausa mi musica en spotify": ("spotify", "pausa"),
    "siguiente cancion en spotify": ("spotify", "siguiente"),
    "cancion anterior en spotify": ("spotify", "anterior"),
}


class AIService:
    def __init__(self):
        self.memory = MemoryService()

    def interpretar(self, texto):
        acceso = ACCESOS.get(normalizar(texto))
        if acceso:
            return {"modulo": acceso[0], "accion": acceso[1], "parametros": {}}
        orden = orden_personal(texto) or orden_correo(texto)
        if orden:
            return orden

        musica = musica_preferida(self.memory)
        if musica and normalizar(texto) in {"pon mi musica favorita", "pon mi musica de hoy",
                                           "pon la musica que me gusta", "pon mi musica preferida"}:
            return {"modulo": "spotify", "accion": "reproducir_busqueda",
                    "parametros": {"busqueda": musica}}

        contexto_memoria = self.memory.contexto_para_ai(
            consulta=texto
        )

        if musica:
            contexto_memoria += f"\nPreferencia musical de hoy: {musica}"
        resultado = interpretar_comando(
            texto_usuario=texto,
            memoria_contexto=contexto_memoria,
            estilo=estilo(self.memory, obtener_contexto()["conduciendo"]),
        )
        # El modelo no decide qué cuerpo transmitir ni cuándo leerlo en voz alta.
        if resultado.get("modulo") == "gmail" and resultado.get("accion") in {"leer", "borrador"}:
            return {"modulo": "none", "accion": "none", "parametros": {
                "respuesta": "Indica el número de la lista. Por ejemplo, «Léeme el segundo»."
            }}
        return resultado
