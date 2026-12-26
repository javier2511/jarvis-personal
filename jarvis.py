from __future__ import annotations

from typing import Any, Dict, List, Tuple

from services.action_service import ActionService
from services.ai_service import AIService
from services.voice_service import VoiceService
from services.task_commands import orden_pendiente


class Jarvis:
    def __init__(self):
        self.nombre = "Jarvis"
        self.version = "3.5.1"
        self.estado = "en_espera"

        self.voice = VoiceService()
        self.ai = AIService()
        self.actions = ActionService()

        print(f"{self.nombre} {self.version} inicializado.")

    def cambiar_estado(self, nuevo_estado):
        self.estado = nuevo_estado

    def escuchar(self):
        self.cambiar_estado("escuchando")
        return self.voice.escuchar()

    def hablar(self, texto):
        self.cambiar_estado("hablando")
        self.voice.hablar(str(texto))
        self.cambiar_estado("en_espera")

    def interpretar(self, texto_usuario):
        self.cambiar_estado("pensando")
        return self.ai.interpretar(texto_usuario)

    def ejecutar(self, interpretacion):
        self.cambiar_estado("ejecutando")
        return self.actions.ejecutar(interpretacion)

    def procesar_comando(self, texto_usuario, lista_id=None):
        try:
            pendiente = orden_pendiente(texto_usuario)
            if pendiente is not None:
                self.cambiar_estado("en_espera")
                return pendiente
            interpretacion = self.interpretar(texto_usuario)
            if interpretacion.get("modulo") == "gmail" and interpretacion.get("accion") in {"leer", "borrador"}:
                interpretacion["parametros"]["lista_id"] = lista_id
            resultado = self.ejecutar(interpretacion)
            modulo = interpretacion.get("modulo")
            if modulo in {"spotify", "calendar"} and isinstance(resultado, str):
                resultado = {"texto": resultado, "actualizar": "musica" if modulo == "spotify" else "agenda"}
            if modulo == "preferencias" and interpretacion.get("parametros", {}).get("tipo") == "correo":
                resultado = {"texto": resultado, "actualizar": "correo"}
            self.cambiar_estado("en_espera")
            return resultado

        except Exception as error:
            print(f"Error procesando comando: {type(error).__name__}")
            self.cambiar_estado("error")
            return "No pude procesar ese mensaje. Revisa la conexión de los servicios e inténtalo de nuevo."

    @staticmethod
    def _normalizar_resultado(resultado: Any) -> Tuple[str, List[Dict[str, Any]]]:
        """Extrae el texto visible y las acciones posteriores.

        Mantiene compatibilidad con resultados antiguos de tipo ``str`` y con
        respuestas estructuradas que usen ``texto``, ``briefing`` o
        ``resultado`` como campo principal.
        """

        if resultado is None:
            return "", []

        if not isinstance(resultado, dict):
            return str(resultado), []

        texto = (
            resultado.get("texto")
            or resultado.get("briefing")
            or resultado.get("mensaje")
            or resultado.get("resultado")
            or ""
        )

        acciones_crudas = resultado.get("acciones") or []
        acciones: List[Dict[str, Any]] = []

        if isinstance(acciones_crudas, dict):
            acciones_crudas = [acciones_crudas]

        if isinstance(acciones_crudas, list):
            for accion in acciones_crudas:
                if isinstance(accion, dict):
                    acciones.append(accion)

        return str(texto), acciones

    @classmethod
    def separar_respuesta(cls, resultado: Any) -> Tuple[str, str, List[Dict[str, Any]]]:
        """Mantiene la lectura habitual salvo que el servicio defina otra."""
        texto, acciones = cls._normalizar_resultado(resultado)
        voz = resultado.get("texto_voz") if isinstance(resultado, dict) else None
        return texto, voz if isinstance(voz, str) else texto, acciones

    def ejecutar_acciones_posteriores(self, acciones: List[Dict[str, Any]]):
        """Procesa acciones posteriores al habla.

        Las acciones de servidor (por ejemplo Spotify) se ejecutan mediante
        ActionService. Las acciones que deben ocurrir en el dispositivo del
        usuario (por ejemplo abrir una URL de Google Maps) se devuelven al
        frontend para que Safari/Chrome las ejecute localmente.
        """

        resultados = []

        for accion in acciones:
            try:
                tipo = str(accion.get("tipo", "")).strip().lower()

                # Esta acción debe ejecutarse en el navegador del usuario,
                # no en Railway. Se devuelve intacta a /accion-despues.
                if tipo == "abrir_url":
                    url = str(accion.get("url", "")).strip()

                    if url:
                        resultados.append({
                            "tipo": "abrir_url",
                            "url": url,
                        })

                    continue

                # Las acciones normales siguen pasando por el router.
                resultados.append(self.actions.ejecutar(accion))

            except Exception as error:
                modulo = accion.get("modulo", "desconocido")
                nombre_accion = accion.get("accion", accion.get("tipo", "desconocida"))
                print(
                    "No se pudo ejecutar la acción posterior "
                    f"{modulo}.{nombre_accion}: {error}"
                )

        return resultados

    def accion_despues_de_hablar(self, resultado):
        """Compatibilidad con llamadas existentes.

        Ya no analiza el texto generado por GPT. Solo ejecuta la lista
        estructurada de acciones incluida en el resultado.
        """

        _, acciones = self._normalizar_resultado(resultado)

        if not acciones:
            return None

        return self.ejecutar_acciones_posteriores(acciones)

    def ciclo_voz(self):
        texto_usuario = self.escuchar()

        if not texto_usuario:
            respuesta = "No entendí."
            self.hablar(respuesta)
            return {
                "usuario": respuesta,
                "resultado": respuesta,
                "salir": False,
            }

        texto_limpio = str(texto_usuario).lower().strip()

        if "jarvis" in texto_limpio:
            texto_limpio = texto_limpio.replace("jarvis", "").strip()

        if texto_limpio == "salir":
            respuesta = "Hasta luego, Javier."
            self.hablar(respuesta)
            return {
                "usuario": texto_usuario,
                "resultado": respuesta,
                "salir": True,
            }

        resultado_crudo = self.procesar_comando(texto_limpio)
        texto_respuesta, texto_voz, acciones = self.separar_respuesta(resultado_crudo)

        if not texto_respuesta:
            texto_respuesta = "La acción terminó, pero no recibí una respuesta para leer."

        if texto_voz:
            self.hablar(texto_voz)
        self.ejecutar_acciones_posteriores(acciones)

        return {
            "usuario": texto_usuario,
            "resultado": texto_respuesta,
            "acciones": acciones,
            "salir": False,
        }
