from __future__ import annotations

import os
import logging
import re
import secrets
from html import escape
import uuid
from pathlib import Path
from typing import Any, Dict

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response, FileResponse, HTMLResponse, RedirectResponse, StreamingResponse
from starlette.background import BackgroundTask
from fastapi.staticfiles import StaticFiles
from openai import OpenAI
from pydantic import BaseModel, Field
from starlette.middleware.sessions import SessionMiddleware

import personal
import access
import alerts
from services import daily_service as diario
from services import expense_service as gastos
from services import note_service as notas
from services import context_service as contexto
from services.alert_service import local, almacen, recomendacion
import session
from jarvis import Jarvis
from services.calendar_service import CalendarService
from services.gmail_service import GmailService
from services.spotify_service import DestinoSpotify, SpotifyService
from services.preference_service import normalizar
from services.tts_service import LecturaDistinta, TTSService, PerfilVoz, perfil_actual
from services import car_voice_service as coche
from services.whoop_service import WhoopService
from services.routine_service import RoutineService


# -----------------------------------------------------------------------------
# APLICACIÓN Y SERVICIOS
# -----------------------------------------------------------------------------

app = FastAPI(title="Jarvis API", version="3.7.0", lifespan=alerts.ciclo)
app.middleware("http")(personal.acceso_privado)
app.include_router(personal.router)
app.include_router(access.router)
app.include_router(alerts.router)
app.include_router(gastos.router)
app.include_router(notas.router)

session_secret = os.getenv("SESSION_SECRET")

if not session_secret:
    raise RuntimeError("Falta SESSION_SECRET en Railway.")

app.add_middleware(
    SessionMiddleware,
    secret_key=session_secret,
    same_site="lax",
    https_only=True,
)

app.mount(
    "/web",
    StaticFiles(directory="web", html=True),
    name="web",
)

jarvis = Jarvis()
tts = TTSService()
openai_client = OpenAI()
spotify_service = SpotifyService()
calendar_service = CalendarService()
gmail_service = GmailService()
whoop_service = WhoopService()
routine_service = RoutineService()
app.state.rutina = routine_service

# -----------------------------------------------------------------------------
# RESPUESTAS Y CONTEXTO

def _preparar_respuesta(
    texto_usuario: str,
    resultado_crudo: Any,
) -> Dict[str, Any]:
    """Convierte cualquier resultado de Jarvis a un contrato web estable."""

    texto_respuesta, texto_voz, acciones = jarvis.separar_respuesta(resultado_crudo)

    if not texto_respuesta:
        texto_respuesta = (
            "La acción terminó, pero no recibí una respuesta para mostrar."
        )

    # Una orden de la libreta no se agrega al historial del modelo ni se lee en voz alta.
    if isinstance(resultado_crudo, dict) and "libreta" in resultado_crudo:
        return {"usuario": texto_usuario, "resultado": texto_respuesta, "texto_voz": "",
                "acciones": [], "libreta": resultado_crudo["libreta"]}
    # Los importes y conceptos del formulario no pasan al contexto del modelo.
    if isinstance(resultado_crudo, dict) and "gastos" in resultado_crudo:
        return {"usuario": texto_usuario, "resultado": texto_respuesta, "texto_voz": "",
                "acciones": [], "gastos": resultado_crudo["gastos"]}
    historial = texto_respuesta
    if isinstance(resultado_crudo, dict):
        if resultado_crudo.get("panel", {}).get("tipo") == "contexto":
            historial = "Mostré el plan del día en pantalla."
        elif resultado_crudo.get("correos"):
            historial = resultado_crudo["correos"]["encabezado"]
        elif resultado_crudo.get("privado"):
            historial = "Borrador preparado en pantalla." if "borrador" in resultado_crudo else "Correo mostrado en pantalla."
    session.recordar_turno(texto_usuario, historial)
    posteriores = [a for a in acciones if a.get("modulo") == "spotify"]
    accion_id = session.preparar_accion(texto_respuesta, posteriores)

    respuesta = {
        "usuario": texto_usuario,
        "resultado": texto_respuesta,
        "texto_voz": texto_voz,
        "acciones": acciones,
        "accion_id": accion_id,
        "estado": jarvis.estado,
    }
    if isinstance(resultado_crudo, dict):
        for campo in ("correos", "borrador", "lectura", "panel", "actualizar"):
            if campo in resultado_crudo:
                respuesta[campo] = resultado_crudo[campo]
    return respuesta


# -----------------------------------------------------------------------------
# MODELOS
# -----------------------------------------------------------------------------


class Comando(BaseModel):
    lista_id: str | None = Field(default=None, max_length=64)
    texto: str = Field(min_length=1, max_length=12000)


class AccionPosterior(BaseModel):
    resultado: str | None = None
    accion_id: str | None = None


# -----------------------------------------------------------------------------
# ENDPOINTS PRINCIPALES
# -----------------------------------------------------------------------------


@app.get("/")
def home() -> Dict[str, str]:
    return {"mensaje": "Jarvis API funcionando", "version": app.version}


@app.get("/panel/{tipo}")
def panel(tipo: str):
    """Lecturas independientes. Sin generar mensajes, ejecutar acciones ni alterar la lista de Gmail."""
    def salud():
        datos = whoop_service.resumen_hoy()
        registro = {"score_state": "SCORED", "created_at": datos.get("recovery_created_at"),
                    "score": {"recovery_score": datos.get("recovery")}}
        ahora = local()
        if recomendacion(registro, ahora):
            session.registrar_panel("salud", (ahora.date(), float(datos["recovery"])))
        return whoop_service.metricas_panel(datos)

    def correo():
        return gmail_service.resumen_matutino() or {"revisados": 0, "urgentes": 0, "importantes": 0}

    fuentes = {
        "agenda": (calendar_service, calendar_service.agenda),
        "correo": (gmail_service, correo),
        "salud": (whoop_service, salud),
        "musica": (spotify_service, spotify_service.reproduccion),
    }
    if tipo not in fuentes:
        raise HTTPException(404, "Panel desconocido.")
    servicio, consultar = fuentes[tipo]
    session.registrar_panel(tipo, None)
    try:
        if not servicio.esta_conectado():
            return {"estado": "desconectado"}
        datos = consultar()
        if tipo in ("agenda", "correo"):
            session.registrar_panel(tipo, datos)
        return {"estado": "ok", "tipo": tipo, "datos": datos}
    except Exception:
        return {"estado": "no_disponible"}


def lecturas_de_hoy(ahora):
    lecturas = session.paneles_recientes()
    if lecturas.get("agenda", {}).get("fecha") != ahora.date().isoformat():
        lecturas.pop("agenda", None)
    salud = lecturas.pop("salud", None)
    if salud and salud[0] == ahora.date():
        lecturas["salud"] = salud[1]
    return lecturas


@app.get("/contexto")
def plan_actual():
    ahora = local()
    servicio = almacen()
    activo, ruta = servicio.trayecto(ahora)
    trayecto = contexto.Bloque(*ruta, "Trayecto al trabajo", "trafico") if ruta else None
    return contexto.calcular(ahora, lecturas_de_hoy(ahora), servicio.pendientes(), trayecto, activo)


class Adelanto(BaseModel):
    id: str = Field(max_length=64)
    vence: int
    nueva: int


@app.post("/contexto/adelantar")
def adelantar(datos: Adelanto):
    # Volver a comprobar la agenda y el plazo original antes de modificar el recordatorio.
    panel("agenda")
    sugerencia = plan_actual()["prioridad"].get("adelantar")
    if (not sugerencia or any(sugerencia[k] != v for k, v in datos.model_dump().items())
            or not almacen().adelantar(datos.id, datos.vence, datos.nueva)):
        raise HTTPException(409, "El horario cambió. Actualiza Mi día y vuelve a revisar la propuesta.")
    return plan_actual()


def procesar(texto, lista_id):
    entrada = notas.orden(texto)
    if entrada:
        return entrada
    gasto = gastos.orden(texto)
    if gasto:
        mensaje = "Revisa los datos antes de guardar." if gasto["vista"] == "nuevo" else "Aquí tienes tus gastos."
        return {"texto": mensaje, "gastos": gasto}
    tema = contexto.intencion(texto)
    if tema:
        recientes = lecturas_de_hoy(local())
        for tipo in ("agenda", "correo", "salud"):
            if tipo not in recientes:
                panel(tipo)
        return contexto.responder(plan_actual(), tema)
    resultado = jarvis.procesar_comando(texto, lista_id)
    if isinstance(resultado, dict):
        if resultado.get("actualizar") in ("agenda", "correo"):
            session.registrar_panel(resultado["actualizar"], None)
        if resultado.get("panel", {}).get("tipo") == "agenda":
            session.registrar_panel("agenda", resultado["panel"]["datos"])
    return resultado


@app.post("/comando")
def ejecutar_comando(comando: Comando) -> Dict[str, Any]:
    resultado_crudo = procesar(comando.texto, comando.lista_id)
    return _preparar_respuesta(comando.texto, resultado_crudo)


@app.post("/voz")
def generar_voz(comando: Comando):
    texto = comando.texto.strip()

    if not texto:
        raise HTTPException(
            status_code=400,
            detail="No se recibió texto para generar el audio.",
        )

    archivo = f"voz_{uuid.uuid4().hex}.mp3"

    try:
        tts.generar_audio(
            texto=texto,
            archivo=archivo,
        )

        return FileResponse(
            archivo,
            media_type="audio/mpeg",
            filename="jarvis.mp3",
            background=BackgroundTask(Path(archivo).unlink, missing_ok=True),
        )

    except Exception as error:
        if os.path.exists(archivo):
            os.remove(archivo)

        raise HTTPException(
            status_code=500,
            detail="No se pudo generar el audio.",
        ) from error


@app.post("/voz/continua")
async def voz_continua(comando: Comando):
    texto = comando.texto.strip()
    if not texto or len(texto) > 2400:
        raise HTTPException(422, "Bloque de voz inválido.")
    return StreamingResponse(
        tts.transmitir(texto),
        media_type="application/octet-stream",
        headers={"X-Accel-Buffering": "no", "X-Audio-Format": "pcm_s16le;rate=24000;channels=1"},
    )


def _control_voz(texto):
    """Sólo reconocer órdenes autónomas. Una mención dentro de una frase no basta."""
    frase = re.sub(r"^(?:oye[ ,]+)?jarvis[ ,]+", "", normalizar(texto))
    frase = re.sub(r"[, ]+(?:por favor|jarvis)$", "", frase)
    if frase in {
        "termina la conversacion", "terminar conversacion", "finaliza la conversacion",
        "deja de escuchar", "deja de escucharme", "apaga el microfono",
        "desactiva manos libres", "salir de manos libres", "fin de la conversacion",
    }:
        return "terminar"
    if frase in {"", "gracias por ver el video", "subtitulos realizados por la comunidad de amara org",
                 "[musica]", "(musica)", "[silencio]", "(silencio)"}:
        return "reintentar"
    return None


@app.post("/audio")
def procesar_audio(
    audio: UploadFile = File(...),
    lista_id: str | None = Form(None, max_length=64),
    continuo: bool = Form(False),
) -> Dict[str, Any]:
    extension = Path(audio.filename or "").suffix

    if extension.lower() not in {".wav", ".webm", ".m4a", ".mp4", ".ogg", ".mp3", ".mpeg", ".flac"}:
        tipos = {
            "audio/mp4": ".m4a",
            "audio/x-m4a": ".m4a",
            "audio/webm": ".webm",
            "audio/ogg": ".ogg",
            "audio/wav": ".wav",
        }

        extension = tipos.get(audio.content_type, ".webm")

    archivo_audio = f"audio_{uuid.uuid4().hex}{extension}"

    try:
        contenido = audio.file.read(16 * 1024 * 1024 + 1)
        if len(contenido) > 16 * 1024 * 1024:
            raise HTTPException(413, "Audio demasiado largo.")

        if not contenido:
            raise HTTPException(
                status_code=400,
                detail="El archivo de audio está vacío.",
            )

        with open(archivo_audio, "wb") as archivo:
            archivo.write(contenido)

        with open(archivo_audio, "rb") as archivo:
            transcripcion = openai_client.audio.transcriptions.create(
                model="gpt-4o-mini-transcribe",
                file=archivo,
                language="es",
            )

        texto_usuario = (transcripcion.text or "").strip()

        if continuo:
            control = _control_voz(texto_usuario)
            if control:
                return {"control_voz": control, "texto_voz": "", "acciones": []}

        if not texto_usuario:
            raise HTTPException(
                status_code=422,
                detail="No se pudo obtener texto del audio.",
            )

        resultado_crudo = procesar(texto_usuario, lista_id)
        return _preparar_respuesta(texto_usuario, resultado_crudo)

    finally:
        if os.path.exists(archivo_audio):
            os.remove(archivo_audio)


@app.post("/accion-despues")
def ejecutar_accion_despues(datos: AccionPosterior) -> Dict[str, Any]:
    acciones = session.consumir_accion(datos.accion_id, datos.resultado)
    if not acciones:
        raise HTTPException(409, "Acción inexistente, vencida o ya ejecutada.")
    resultados = jarvis.ejecutar_acciones_posteriores(acciones)
    if resultados and isinstance(resultados[0], dict) and resultados[0].get("texto"):
        return {"ok": False, "resultado": [resultados[0]["texto"]]}
    return {"ok": bool(resultados), "resultado": resultados}


# -----------------------------------------------------------------------------
# CAR MODE
# -----------------------------------------------------------------------------



class Horarios(BaseModel):
    manana: bool
    noche: bool


@app.get("/rutinas")
def horarios():
    return diario.estado()


@app.post("/rutinas/ajustes")
def programar(datos: Horarios):
    return diario.configurar(datos.manana, datos.noche)


@app.post("/rutinas/enlace")
def vincular_rutinas():
    return {"clave": diario.clave(True)}


@app.delete("/rutinas/enlace")
def revocar_rutinas():
    diario.clave(False)
    return {"ok": True}


def lectura_diaria(audio, prueba=False):
    if not audio:
        raise HTTPException(503, "El audio todavía no está listo. Puedes leer el resumen en Avisos.")
    return Response(audio, media_type="audio/mpeg", headers={
        "Content-Disposition": 'attachment; filename="Jarvis.mp3"',
        "X-Jarvis-Rutina": "prueba" if prueba else "resumen"})


@app.get("/rutinas/audio/{clave_dia}")
def reproducir_diario(clave_dia: str, request: Request):
    # Safari comprueba la reproducción mediante una primera petición parcial.
    audio = diario.audio_guardado(clave_dia, local())
    if not audio:
        raise HTTPException(404, "Lectura no disponible.")
    headers = {"Accept-Ranges": "bytes"}
    rango = re.fullmatch(r"bytes=(\d{1,15})-(\d{0,15})", request.headers.get("range", ""))
    if rango:
        inicio = int(rango[1])
        fin = min(int(rango[2]), len(audio)-1) if rango[2] else len(audio)-1
        if inicio > fin:
            return Response(status_code=416, headers={"Content-Range": f"bytes */{len(audio)}"})
        headers["Content-Range"] = f"bytes {inicio}-{fin}/{len(audio)}"
        return Response(audio[inicio:fin+1], status_code=206, media_type="audio/mpeg", headers=headers)
    return Response(audio, media_type="audio/mpeg", headers=headers)


@app.post("/rutinas/atajo")
async def atajo_diario(request: Request):
    try:
        audio = await diario.atajo(request.headers.get("x-jarvis-rutina"), routine_service)
        if audio == b"":
            return Response(status_code=204)
        if audio is not None:
            return lectura_diaria(audio)
        return lectura_diaria(await diario.prueba(), prueba=True)
    except PermissionError:
        raise HTTPException(401, "Falta una clave de rutinas válida.")
    except Exception:
        raise HTTPException(503, "La lectura no está disponible.")


@app.post("/bienvenida")
async def bienvenida():
    perfil = perfil_actual()
    nombre = (os.getenv("JARVIS_USER_NAME", "Javier").split() or ["Javier"])[0][:30]
    texto = f"Bienvenido, {nombre}. Estoy listo. ¿Por dónde empezamos?"
    clave = f"bienvenida_{perfil.voz}_{perfil.ritmo}"
    with almacen().db() as db:
        registro = db.execute("SELECT valor FROM config WHERE nombre=?", (clave,)).fetchone()
        if registro:
            return Response(registro[0], media_type="audio/mpeg")
    try:
        audio = await tts.mp3(texto, perfil, verificar=True)
    except Exception:
        raise HTTPException(503, "No pude preparar la bienvenida.")
    with almacen().db() as db:
        db.execute("INSERT OR REPLACE INTO config VALUES(?,?)", (clave, audio))
    return Response(audio, media_type="audio/mpeg")


@app.get("/voz/perfil")
def opciones_voz():
    return coche.estado()


def mp3(datos, motor="guardado"):
    return Response(datos, media_type="audio/mpeg", headers={
        "Content-Disposition": 'attachment; filename="Jarvis-CarPlay.mp3"', "X-Motor-Voz": motor})


@app.post("/voz/muestra")
async def muestra_voz(perfil: PerfilVoz):
    try:
        audio, motor = await coche.muestra(perfil, tts)
    except LecturaDistinta:
        raise HTTPException(503, "La voz cambió el saludo. No guardé esa toma. Prueba de nuevo.")
    except Exception as exc:
        logging.warning("Muestra de voz no disponible (%s)", type(exc).__name__)
        raise HTTPException(503, "No pude generar esta voz. Inténtalo de nuevo.")
    return mp3(audio, motor)


@app.post("/voz/perfil")
def guardar_voz(perfil: PerfilVoz):
    if not coche.guardar(perfil):
        raise HTTPException(409, "Primero escucha la muestra.")
    return coche.estado()


@app.post("/car/enlace")
def activar_enlace():
    clave = coche.emitir_clave()
    if not clave:
        raise HTTPException(409, "Guarda tu voz antes de crear el enlace.")
    return {"clave": clave}


@app.delete("/car/enlace")
def eliminar_enlace():
    coche.revocar()
    return {"ok": True}


@app.post("/car/conectar")
@app.post("/car/desconectar")
def enlace_atajos(request: Request):
    conectar = request.url.path == "/car/conectar"
    try:
        audio = coche.evento(request.headers.get("x-jarvis-car"), conectar)
    except PermissionError:
        raise HTTPException(401, "Falta la clave de CarPlay o ya no está activa.")
    return mp3(audio) if conectar else {"ok": True}


@app.get("/car/start")
def car_mode_start() -> Dict[str, Any]:
    """
    Endpoint pensado para una Automatización de Atajos al conectar CarPlay.

    Devuelve texto para que el iPhone lo diga y las acciones que Jarvis
    debe ejecutar después (Spotify en iPhone).
    """
    resultado_crudo = routine_service.modo_conduccion()
    session.usar_conduccion(True)
    return _preparar_respuesta(
        "Activar modo conducción",
        resultado_crudo,
    )


@app.post("/car/start")
def car_mode_start_post() -> Dict[str, Any]:
    # POST permite usar el mismo endpoint cómodamente desde Atajos.
    return car_mode_start()

# -----------------------------------------------------------------------------
# SPOTIFY
# -----------------------------------------------------------------------------


class TelefonoSpotify(BaseModel):
    clave: str = Field(pattern=r"^[0-9a-f]{64}$")


@app.get("/spotify/cuenta")
def cuenta_spotify():
    # Solo para comprobar que el iPhone y Jarvis usan la misma cuenta.
    try:
        nombre = spotify_service.cliente().current_user().get("display_name")
    except Exception:
        nombre = None
    return {"nombre": nombre}


@app.get("/spotify/iphone")
def telefonos_spotify():
    try:
        return spotify_service.configurar_iphone()
    except DestinoSpotify as error:
        raise HTTPException(503, str(error)) from error


@app.post("/spotify/iphone/buscar")
async def buscar_iphone():
    spotify_service.buscar_en_segundo_plano()
    return {"buscando": True}


@app.post("/spotify/iphone")
def elegir_iphone(datos: TelefonoSpotify):
    try:
        return spotify_service.configurar_iphone(datos.clave)
    except DestinoSpotify as error:
        raise HTTPException(409, str(error)) from error


@app.get("/spotify/login")
def spotify_login(request: Request):
    state = secrets.token_urlsafe(32)
    request.session["spotify_oauth_state"] = state
    url = spotify_service.obtener_url_autorizacion(state=state)
    return RedirectResponse(url=url)


@app.get("/spotify/callback")
def spotify_callback(
    request: Request,
    state: str | None = None,
    code: str | None = None,
    error: str | None = None,
):
    if error:
        return HTMLResponse(
            content=f"""
            <h2>No se pudo conectar Spotify</h2>
            <p>{escape(error)}</p>
            """,
            status_code=400,
        )

    if not code:
        raise HTTPException(
            status_code=400,
            detail="Spotify no devolvió un código.",
        )

    if not state or state != request.session.pop("spotify_oauth_state", None):
        raise HTTPException(400, "El estado OAuth de Spotify no coincide.")
    spotify_service.procesar_callback(code)

    return HTMLResponse(
        content="""
        <html>
            <body style="
                background:#020711;
                color:#dffcff;
                font-family:Arial;
                text-align:center;
                padding-top:80px;
            ">
                <h1>Spotify conectado</h1>
                <p>Ya puedes regresar a Jarvis.</p>
                <a href="/web/#spotify" style="color:#25dfff;">
                    Volver a Jarvis
                </a>
            </body>
        </html>
        """
    )


@app.get("/spotify/status")
def spotify_status() -> Dict[str, Any]:
    return {
        "conectado": spotify_service.esta_conectado(),
        "cache_path": spotify_service.cache_path,
    }


# -----------------------------------------------------------------------------
# GOOGLE CALENDAR
# -----------------------------------------------------------------------------


@app.get("/google/login")
def google_login(request: Request):
    authorization_url, state, code_verifier = (
        calendar_service.obtener_url_autorizacion()
    )

    request.session["google_oauth_state"] = state
    request.session["google_code_verifier"] = code_verifier

    return RedirectResponse(url=authorization_url)


@app.get("/google/callback")
def google_callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
):
    if error:
        return HTMLResponse(
            content=f"""
            <html>
                <body style="
                    background:#020711;
                    color:#dffcff;
                    font-family:Arial;
                    text-align:center;
                    padding-top:80px;
                ">
                    <h1>No se pudo conectar Google</h1>
                    <p>{escape(error)}</p>
                    <a href="/web/" style="color:#25dfff;">
                        Volver a Jarvis
                    </a>
                </body>
            </html>
            """,
            status_code=400,
        )

    if not code:
        raise HTTPException(
            status_code=400,
            detail="Google no devolvió un código.",
        )

    expected_state = request.session.get("google_oauth_state")

    if not expected_state or state != expected_state:
        raise HTTPException(
            status_code=400,
            detail="El estado OAuth de Google no coincide.",
        )

    code_verifier = request.session.get("google_code_verifier")

    if not code_verifier:
        raise HTTPException(
            status_code=400,
            detail=(
                "No se encontró el code verifier de Google. "
                "Inicia nuevamente desde /google/login."
            ),
        )

    calendar_service.procesar_callback(
        code=code,
        state=state,
        code_verifier=code_verifier,
    )

    request.session.pop("google_oauth_state", None)
    request.session.pop("google_code_verifier", None)

    return HTMLResponse(
        content="""
        <html>
            <body style="
                background:#020711;
                color:#dffcff;
                font-family:Arial;
                text-align:center;
                padding-top:80px;
            ">
                <h1>Google Calendar conectado</h1>
                <p>
                    Jarvis ya puede consultar y administrar tu calendario.
                </p>
                <a
                    href="/web/"
                    style="color:#25dfff;font-size:18px;"
                >
                    Volver a Jarvis
                </a>
            </body>
        </html>
        """
    )


@app.get("/google/status")
def google_status() -> Dict[str, bool]:
    return {
        "conectado": calendar_service.esta_conectado(),
    }

# -----------------------------------------------------------------------------
# WHOOP
# -----------------------------------------------------------------------------


@app.get("/whoop/login")
def whoop_login(request: Request):

    authorization_url, state = (
        whoop_service.obtener_url_autorizacion()
    )

    request.session["whoop_oauth_state"] = state

    return RedirectResponse(
        url=authorization_url
    )


@app.get("/whoop/callback")
def whoop_callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
):

    if error:

        return HTMLResponse(
            content=f"""
            <html>
                <body style="
                    background:#020711;
                    color:#dffcff;
                    font-family:Arial;
                    text-align:center;
                    padding-top:80px;
                ">
                    <h1>No se pudo conectar WHOOP</h1>
                    <p>{escape(error)}</p>

                    <a
                        href="/web/"
                        style="color:#25dfff;"
                    >
                        Volver a Jarvis
                    </a>
                </body>
            </html>
            """,
            status_code=400,
        )

    if not code:

        raise HTTPException(
            status_code=400,
            detail="WHOOP no devolvió un código.",
        )

    expected_state = request.session.get(
        "whoop_oauth_state"
    )

    if (
        not expected_state
        or not state
        or state != expected_state
    ):

        raise HTTPException(
            status_code=400,
            detail=(
                "El estado OAuth de WHOOP "
                "no coincide."
            ),
        )

    whoop_service.procesar_callback(
        code=code
    )

    request.session.pop(
        "whoop_oauth_state",
        None,
    )

    return HTMLResponse(
        content="""
        <html>
            <body style="
                background:#020711;
                color:#dffcff;
                font-family:Arial;
                text-align:center;
                padding-top:80px;
            ">

                <h1>WHOOP conectado</h1>

                <p>
                    Jarvis ya tiene autorización
                    para consultar tus datos de WHOOP.
                </p>

                <a
                    href="/web/"
                    style="
                        color:#25dfff;
                        font-size:18px;
                    "
                >
                    Volver a Jarvis
                </a>

            </body>
        </html>
        """
    )


@app.get("/whoop/status")
def whoop_status() -> Dict[str, Any]:

    return {
        "conectado":
            whoop_service.esta_conectado(),

        "token_path":
            str(whoop_service.token_path),
    }
@app.get("/whoop/today")
def whoop_today() -> Dict[str, Any]:

    try:

        return {
            "ok": True,
            "datos":
                whoop_service.resumen_hoy(),
        }

    except Exception as error:

        raise HTTPException(
            status_code=500,
            detail=str(error),
        ) from error
# ---------------------------
# --------------------------------------------------
# LEGALES
# -----------------------------------------------------------------------------


@app.get("/privacy", response_class=HTMLResponse)
def privacy():
    with open("web/legal/privacy.html", encoding="utf-8") as archivo:
        return archivo.read()


@app.get("/terms", response_class=HTMLResponse)
def terms():
    with open("web/legal/terms.html", encoding="utf-8") as archivo:
        return archivo.read()
