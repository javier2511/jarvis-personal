import session
from session import actualizar_estado
from services.preference_service import ejecutar_preferencia
from system import abrir_programa

from services.calendar_service import CalendarService
from services.memory_service import MemoryService
from services.routine_service import RoutineService
from services.spotify_service import DestinoSpotify, SpotifyService
from spotipy.exceptions import SpotifyException
from services.sports_service import SportsService
from datetime import datetime, timedelta
from services.maps_service import MapsService
from services.places_service import PlacesService
from services.whoop_service import WhoopService
from services.gmail_service import GmailService


calendar = CalendarService()
memory = MemoryService()
routine = RoutineService()
spotify_api = SpotifyService()
sports = SportsService()
maps = MapsService()
places = PlacesService()
whoop = WhoopService()
gmail = GmailService()


def ejecutar_calendar(accion, parametros):
    if accion == "eventos_hoy":
        agenda = calendar.agenda()
        return {"texto": calendar.texto_agenda(agenda), "panel": {"tipo": "agenda", "datos": agenda}}

    if accion == "proximo_evento":
        return calendar.proximo_evento()

    if accion == "crear_evento":
        titulo = parametros.get("titulo", "").strip()
        inicio = parametros.get("inicio")
        fin = parametros.get("fin")

        if not titulo:
            return "Necesito saber el título del evento."

        if not inicio:
            return "Necesito saber la fecha y hora del evento."

        if not fin:
            try:
                inicio_dt = datetime.fromisoformat(
                    str(inicio).replace("Z", "+00:00")
                )
                fin_dt = inicio_dt + timedelta(hours=1)
                fin = fin_dt.isoformat()
            except ValueError:
                return (
                    "Entendí el evento, pero no pude interpretar "
                    "correctamente la fecha y la hora."
                )

        return calendar.crear_evento(
            titulo,
            inicio,
            fin,
        )
    if accion == "buscar_eventos":
        texto = parametros.get("texto", "").strip()
        if not texto:
            return "Necesito saber qué evento quieres buscar."
        return calendar.buscar_eventos(texto)

    if accion == "mover_evento":
        texto = parametros.get("texto", "").strip()
        nuevo_inicio = parametros.get("nuevo_inicio")
        nuevo_fin = parametros.get("nuevo_fin")

        if not texto or not nuevo_inicio or not nuevo_fin:
            return "Necesito el evento y su nueva fecha de inicio y fin."

        return calendar.mover_evento(
            texto,
            nuevo_inicio,
            nuevo_fin,
        )

    if accion == "eliminar_evento":
        texto = parametros.get("texto", "").strip()
        if not texto:
            return "Necesito saber qué evento quieres eliminar."
        return calendar.eliminar_evento(texto)

    return f"No conozco la acción de calendario: {accion}"


def ejecutar_system(accion, parametros):
    if accion == "abrir_programa":
        programa = parametros.get("programa", "").strip()
        if not programa:
            return "Necesito saber qué programa quieres abrir."
        return abrir_programa(programa)

    return f"Acción de sistema no reconocida: {accion}"


def ejecutar_memory(accion, parametros):
    if accion == "guardar":
        contenido = parametros.get("contenido", "").strip()

        if not contenido:
            return "Necesito saber qué quieres que recuerde."

        recuerdo = memory.guardar(
            contenido=contenido,
            categoria=parametros.get("categoria", "otro"),
            importancia=parametros.get("importancia", 3),
            etiquetas=parametros.get("etiquetas", []),
        )

        if recuerdo.get("duplicado"):
            return "Eso ya lo recordaba."

        return f"Entendido. Recordaré que {contenido}"

    if accion == "consultar":
        consulta = parametros.get("consulta", "").strip()

        if not consulta:
            return "Necesito saber qué recuerdo quieres consultar."

        resultados = memory.buscar(consulta)

        if not resultados:
            return "No encontré ningún recuerdo relacionado."

        return memory.resumen_para_voz(resultados)

    if accion == "listar":
        recuerdos = memory.listar()

        if not recuerdos:
            return "Todavía no tengo recuerdos guardados sobre ti."

        return memory.resumen_para_voz(recuerdos)

    if accion == "eliminar":
        return "Abre Memoria y confirma qué recuerdo quieres borrar. Así evitamos perder otros datos."

    return f"Acción de memoria no reconocida: {accion}"


def ejecutar_spotify(accion, parametros):
    dispositivo = parametros.get("dispositivo")
    if isinstance(dispositivo, str):
        dispositivo = dispositivo.strip() or None
    else:
        dispositivo = None

    if accion in {"abrir", "reproducir", "reanudar"}:
        return spotify_api.reproducir(
            dispositivo=dispositivo
        )

    if accion == "reproducir_busqueda":
        busqueda = parametros.get("busqueda", "").strip()

        if not busqueda:
            return "Necesito saber qué quieres reproducir."

        return spotify_api.reproducir_busqueda(
            busqueda,
            dispositivo=dispositivo,
        )

    if accion == "pausa":
        return spotify_api.pausar()

    if accion == "siguiente":
        return spotify_api.siguiente()

    if accion == "anterior":
        return spotify_api.anterior()

    if accion == "cancion_actual":
        datos = spotify_api.reproduccion()
        return {"texto": spotify_api.texto_reproduccion(datos), "panel": {"tipo": "musica", "datos": datos}}

    return f"No conozco la acción de Spotify: {accion}"


def ejecutar_routine(accion, parametros):
    if accion == "buenas_noches":
        from services.daily_service import buenas_noches
        from services.alert_service import local
        return buenas_noches(routine, local())

    if accion == "buenos_dias":
        return routine.buenos_dias()

    return f"No conozco la rutina: {accion}"


def ejecutar_sports(accion, parametros):
    equipo = parametros.get("equipo", "").strip()

    if not equipo:
        return "Necesito saber de qué equipo quieres información."

    if accion == "proximo_evento":
        return sports.proximo_evento(equipo)

    if accion == "ultimo_resultado":
        return sports.ultimo_resultado(equipo)

    if accion == "noticias_equipo":
        return sports.noticias_equipo(
            equipo=equipo,
            limite=3,
        )

    return f"No conozco la acción deportiva: {accion}"

def ejecutar_maps(accion, parametros):

    if accion == "abrir_ruta":
        destino = parametros.get("destino", "").strip()
        if not destino:
            return "Necesito un destino."
        return maps.abrir_ruta(destino)

    if accion == "abrir_lugar":
        lugar = parametros.get("lugar", "").strip()
        if not lugar:
            return "Necesito un lugar."
        return maps.abrir_lugar(lugar)

    if accion == "guardar_lugar":
        alias = parametros.get("alias", "").strip()
        destino = parametros.get("destino", "").strip()
        if not alias:
            return "Necesito saber cómo quieres llamar a ese lugar."
        if not destino:
            return "Necesito la dirección o ubicación del lugar."
        return places.guardar(alias, destino)

    if accion == "listar_lugares":
        return places.resumen()

    if accion == "eliminar_lugar":
        return "Abre Memoria y confirma el lugar exacto que quieres borrar."

    return "Acción de Maps no reconocida."

def _formatear_horas(horas):
    if horas is None:
        return None

    total_minutos = int(round(float(horas) * 60))
    horas_enteras = total_minutos // 60
    minutos = total_minutos % 60

    if horas_enteras and minutos:
        return f"{horas_enteras} horas {minutos} minutos"

    if horas_enteras:
        return f"{horas_enteras} horas"

    return f"{minutos} minutos"


def ejecutar_whoop(accion, parametros):
    datos = whoop.resumen_hoy()
    return {"texto": _texto_whoop(accion, datos),
            "panel": {"tipo": "salud", "datos": whoop.metricas_panel(datos)}}


def _texto_whoop(accion, datos):

    recovery = datos.get("recovery")
    hrv = datos.get("hrv")
    rhr = datos.get("resting_heart_rate")
    strain = datos.get("strain")
    sleep_hours = datos.get("sleep_hours")
    sleep_performance = datos.get("sleep_performance")
    sleep_efficiency = datos.get("sleep_efficiency")
    sleep_consistency = datos.get("sleep_consistency")

    if accion == "resumen_hoy":
        partes = []

        if recovery is not None:
            partes.append(f"Tu recovery de hoy es {round(float(recovery))} por ciento")

        if sleep_hours is not None:
            partes.append(f"dormiste {_formatear_horas(sleep_hours)}")

        if sleep_performance is not None:
            partes.append(
                f"con un rendimiento de sueño de {round(float(sleep_performance))} por ciento"
            )

        if hrv is not None:
            partes.append(f"tu HRV fue de {round(float(hrv), 1)} milisegundos")

        if rhr is not None:
            partes.append(
                f"y tu frecuencia cardiaca en reposo fue de {round(float(rhr))} latidos por minuto"
            )

        if strain is not None:
            partes.append(f"Tu strain actual es {round(float(strain), 1)}")

        if not partes:
            return "WHOOP está conectado, pero todavía no tengo métricas disponibles para hoy."

        return ". ".join(partes) + "."

    if accion == "recovery":
        if recovery is None:
            return "WHOOP todavía no tiene un recovery disponible para hoy."
        return f"Tu recovery de hoy es {round(float(recovery))} por ciento."

    if accion == "sueno":
        if sleep_hours is None:
            return "WHOOP todavía no tiene un registro de sueño disponible."

        respuesta = f"Dormiste {_formatear_horas(sleep_hours)}"

        if sleep_performance is not None:
            respuesta += (
                f", con un rendimiento de sueño de "
                f"{round(float(sleep_performance))} por ciento"
            )

        if sleep_efficiency is not None:
            respuesta += (
                f" y una eficiencia de "
                f"{round(float(sleep_efficiency), 1)} por ciento"
            )

        if sleep_consistency is not None:
            respuesta += (
                f". Tu consistencia fue de "
                f"{round(float(sleep_consistency))} por ciento"
            )

        return respuesta + "."

    if accion == "hrv":
        if hrv is None:
            return "WHOOP todavía no tiene un HRV disponible para hoy."
        return f"Tu HRV de hoy fue de {round(float(hrv), 1)} milisegundos."

    if accion == "rhr":
        if rhr is None:
            return (
                "WHOOP todavía no tiene una frecuencia cardiaca "
                "en reposo disponible para hoy."
            )
        return (
            f"Tu frecuencia cardiaca en reposo fue de "
            f"{round(float(rhr))} latidos por minuto."
        )

    if accion == "strain":
        if strain is None:
            return "WHOOP todavía no tiene strain disponible para hoy."
        return f"Tu strain actual es {round(float(strain), 1)}."

    return f"No conozco la acción de WHOOP: {accion}"

def ejecutar_preferencias(accion, parametros):
    if accion == "salir_conduccion":
        session.usar_conduccion(False)
        return "Modo conducción desactivado."
    return ejecutar_preferencia(memory, accion, parametros)


def ejecutar_gmail(accion, parametros):
    if accion in {"leer", "borrador"}:
        return gmail.seleccionar(accion, **parametros)

    session.guardar_lista()
    if accion == "correos_hoy":
        return gmail.correos_hoy()

    if accion == "importantes":
        return gmail.importantes()

    if accion == "ultimos":
        return gmail.ultimos()

    if accion == "buscar":
        consulta = parametros.get(
            "consulta",
            "",
        ).strip()

        if not consulta:
            return "Necesito saber qué correo quieres buscar."

        return gmail.buscar(
            consulta
        )

    if accion == "de_remitente":
        remitente = parametros.get(
            "remitente",
            "",
        ).strip()

        if not remitente:
            return "Necesito saber de quién quieres buscar correos."

        return gmail.de_remitente(
            remitente
        )

    return f"No conozco la acción de Gmail: {accion}"

def ejecutar_none(accion, parametros):
    respuesta = parametros.get("respuesta")
    if isinstance(respuesta, str) and respuesta.strip():
        return respuesta.strip()
    return "¿Me das un poco más de detalle, Javier?"


def ejecutar_interpretacion(interpretacion):
    if not isinstance(interpretacion, dict):
        return "La interpretación recibida no es válida."

    modulo = interpretacion.get("modulo", "none")
    accion = interpretacion.get("accion", "none")
    parametros = interpretacion.get("parametros") or {}

    ejecutores = {
        "system": ejecutar_system,
        "memory": ejecutar_memory,
        "spotify": ejecutar_spotify,
        "calendar": ejecutar_calendar,
        "routine": ejecutar_routine,
        "sports": ejecutar_sports,
        "none": ejecutar_none,
        "maps": ejecutar_maps,
        "whoop": ejecutar_whoop,
        "gmail": ejecutar_gmail,
        "preferencias": ejecutar_preferencias,
    }

    ejecutor = ejecutores.get(modulo)

    if not ejecutor:
        return f"Módulo no reconocido: {modulo}"

    try:
        resultado = ejecutor(accion, parametros)
    except DestinoSpotify as error:
        return {"texto": str(error)}
    except SpotifyException:
        return {"texto": "Spotify no pudo completar la orden. Abre Spotify en tu iPhone y vuelve a intentarlo."}

    if modulo != "none":
        actualizar_estado(modulo, accion)

    return resultado
