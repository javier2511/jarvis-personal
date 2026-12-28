"""Resúmenes diarios de un solo propietario. Horas locales de Ciudad de México."""
import asyncio
import hashlib
import logging
import os
import secrets
from datetime import datetime, timedelta

from services.alert_service import CDMX, almacen, local
from services.mail_priority import ORDEN
from services.tts_service import TTSService

HORAS = {"manana": 7, "noche": 22}
TITULOS = {"manana": "Buenos días", "noche": "Resumen de tu día"}
_generando = asyncio.Lock()


def _corto(valor, limite=88):
    texto = " ".join(str(valor or "").split())
    return texto if len(texto) <= limite else texto[:limite].rsplit(" ", 1)[0] + "…"


def _agenda(rutina, ahora):
    eventos = rutina.calendar.agenda(ahora.date().isoformat())["eventos"]
    if not eventos:
        return "Hoy no había eventos en tu calendario."
    lista = [_corto(e["titulo"], 62) for e in eventos[:3]]
    total = "al menos 20" if len(eventos) >= 20 else str(len(eventos))
    inicio = "Hoy tenías un evento en agenda" if len(eventos) == 1 else f"Hoy tenías {total} eventos en agenda"
    return inicio + ". " + ". ".join(lista) + "."


def _correo(rutina, ahora):
    inicio = ahora.replace(hour=0, minute=0, second=0, microsecond=0)
    consulta = f"in:inbox after:{int(inicio.timestamp())-1} -category:promotions -category:social"
    mensajes = rutina.gmail._buscar(consulta, limite=20, encabezados=True)
    if not mensajes:
        return "No encontré correos relevantes de hoy en tu bandeja."
    asuntos = []
    for m in sorted(mensajes, key=lambda m: ORDEN[m["prioridad"]]):
        asunto = _corto(m.get("asunto")) or "Sin asunto"
        if asunto not in asuntos:
            asuntos.append(asunto)
        if len(asuntos) == 3:
            break
    return "En tu correo de hoy destacan estos asuntos. " + ". ".join(asuntos) + "."


def _hoy(fecha, ahora):
    if not fecha:
        return False
    return datetime.fromisoformat(fecha.replace("Z", "+00:00")).astimezone(CDMX).date() == ahora.date()


def _salud(rutina, ahora):
    datos = rutina.whoop.resumen_hoy()
    partes = []
    if datos.get("recovery") is not None and _hoy(datos.get("recovery_created_at"), ahora):
        partes.append(f"recuperación del {datos['recovery']:g} por ciento")
    if datos.get("strain") is not None and _hoy(datos.get("cycle_updated_at"), ahora):
        partes.append(f"esfuerzo de {datos['strain']:.1f}".replace(".", ","))
    if datos.get("sleep_hours") is not None and _hoy(datos.get("sleep_end"), ahora):
        h, m = divmod(round(datos["sleep_hours"] * 60), 60)
        partes.append(f"{h} horas y {m} minutos de sueño")
    return "WHOOP registró " + ", ".join(partes) + "." if partes else "WHOOP aún no tiene métricas de hoy."


def _clima(rutina, ahora):
    return rutina.weather.resumen_noche(rutina.city)


def buenas_noches(rutina, ahora):
    nombre = (os.getenv("JARVIS_USER_NAME", "Javier").split() or ["Javier"])[0][:30]
    partes = [f"Buenas noches, {nombre}."]
    faltan = []
    for etiqueta, consulta in [("Calendar", _agenda), ("Gmail", _correo), ("WHOOP", _salud), ("el clima", _clima)]:
        try:
            partes.append(consulta(rutina, ahora))
        except Exception as exc:
            logging.warning("Resumen nocturno sin %s (%s)", etiqueta, type(exc).__name__)
            faltan.append(etiqueta)
    if faltan:
        partes.append("No pude consultar " + ", ".join(faltan) + ".")
    partes.append("Que descanses.")
    return " ".join(partes)


def guion(rutina, turno, ahora):
    if turno == "noche":
        return buenas_noches(rutina, ahora)
    # La rutina manual también ofrece Spotify. El horario solo utiliza la lectura.
    return rutina.buenos_dias()["texto"]


def ventanas(ahora):
    for turno, hora in HORAS.items():
        cita = ahora.replace(hour=hora, minute=0, second=0, microsecond=0)
        if cita - timedelta(minutes=4) <= ahora < cita + timedelta(hours=1):
            yield turno, cita, f"{turno}-{cita.date().isoformat()}"


def activas(db):
    fila = db.execute("SELECT valor FROM config WHERE nombre='horarios'").fetchone()
    return set(fila[0].split(",")) if fila and fila[0] else set()


def estado():
    with almacen().db() as db:
        activados = activas(db)
        datos = dict(db.execute("SELECT nombre, valor FROM config WHERE nombre IN ('clave_diaria','ultimo_diario')"))
    ahora = local()
    citas = [ahora.replace(hour=HORAS[t], minute=0, second=0, microsecond=0) for t in activados if t in HORAS]
    proxima = min((c if c > ahora else c + timedelta(days=1) for c in citas), default=None)
    return {"manana":"manana" in activados, "noche":"noche" in activados,
            "proxima": int(proxima.timestamp()) if proxima else None,
            "horas": HORAS, "zona": str(CDMX), "enlazado": "clave_diaria" in datos,
            "ultimo": datos.get("ultimo_diario")}


def configurar(manana, noche):
    seleccion = [k for k, v in (("manana", manana), ("noche", noche)) if v]
    with almacen().db() as db:
        db.execute("INSERT OR REPLACE INTO config VALUES('horarios',?)", (",".join(seleccion),))
        for turno in HORAS.keys() - set(seleccion):
            db.execute("DELETE FROM diarios WHERE turno=?", (turno,))
            db.execute("DELETE FROM avisos WHERE tipo='diario' AND clave LIKE ?", (turno+"-%",))
    return estado()


def clave(nueva):
    valor = secrets.token_urlsafe(32) if nueva else None
    with almacen().db() as db:
        db.execute("DELETE FROM config WHERE nombre IN ('clave_diaria','ultimo_diario')")
        if nueva:
            db.execute("INSERT INTO config VALUES('clave_diaria',?)", (hashlib.sha256(valor.encode()).digest(),))
    return valor


def autorizado(db, valor):
    fila = db.execute("SELECT valor FROM config WHERE nombre='clave_diaria'").fetchone()
    return bool(fila and valor and len(valor) <= 128 and secrets.compare_digest(
        fila[0], hashlib.sha256(valor.encode()).digest()))


def publicar(ahora):
    servicio = almacen()
    ts = int(ahora.timestamp())
    with servicio.db() as db:
        db.execute("DELETE FROM diarios WHERE cita<=?", (ts - 86400,))
        for turno, cita, clave_dia in ventanas(ahora):
            if ahora < cita or turno not in activas(db):
                continue
            fila = db.execute("SELECT texto FROM diarios WHERE clave=?", (clave_dia,)).fetchone()
            if fila:
                servicio.emitir(db, clave_dia, "diario", TITULOS[turno], fila[0],
                                cita, cita + timedelta(days=1))


async def preparar(rutina, ahora):
    for turno, cita, clave_dia in ventanas(ahora):
        async with _generando:
            with almacen().db() as db:
                if turno not in activas(db):
                    continue
                fila = db.execute("SELECT texto, audio IS NOT NULL, reintento, intentos FROM diarios WHERE clave=?",
                                  (clave_dia,)).fetchone()
            if fila and (fila[1] or fila[2] > ahora.timestamp() or fila[3] >= 4):
                continue
            if not fila:
                texto = await asyncio.to_thread(guion, rutina, turno, ahora)
                if not texto.strip():
                    raise ValueError("Resumen vacío")
                with almacen().db() as db:
                    if turno not in activas(db):
                        continue
                    db.execute("INSERT OR IGNORE INTO diarios(clave,turno,cita,texto) VALUES(?,?,?,?)",
                               (clave_dia, turno, int(cita.timestamp()), texto))
            else:
                texto = fila[0]
            with almacen().db() as db:
                db.execute("UPDATE diarios SET intentos=intentos+1, reintento=? WHERE clave=?",
                           (int(ahora.timestamp())+90, clave_dia))
            audio = await asyncio.wait_for(TTSService().mp3(texto), timeout=105)
            with almacen().db() as db:
                db.execute("UPDATE diarios SET audio=? WHERE clave=?", (audio, clave_dia))


async def ciclo(rutina):
    while True:
        try:
            ahora = local()
            if any(ventanas(ahora)):
                await preparar(rutina, ahora)
        except Exception as exc:
            logging.warning("No pude preparar la rutina (%s)", type(exc).__name__)
            await asyncio.sleep(45)
        await asyncio.sleep(5)


def audio_guardado(clave_dia, ahora):
    with almacen().db() as db:
        ts = int(ahora.timestamp())
        fila = db.execute("SELECT audio FROM diarios WHERE clave=? AND cita<=? AND cita>?",
                          (clave_dia, ts, ts-86400)).fetchone()
        return fila[0] if fila else None


async def atajo(valor, rutina):
    with almacen().db() as db:
        if not autorizado(db, valor):
            raise PermissionError
        seleccion = activas(db)
    ahora = local()
    for turno, cita, clave_dia in ventanas(ahora):
        if ahora < cita:
            continue
        if turno not in seleccion:
            return b""
        # Al reiniciar el servidor justo a la hora, espera al generador compartido.
        if not audio_guardado(clave_dia, ahora):
            await preparar(rutina, ahora)
        audio = audio_guardado(clave_dia, ahora)
        if audio:
            with almacen().db() as db:
                if not autorizado(db, valor) or turno not in activas(db):
                    raise PermissionError
                db.execute("INSERT OR REPLACE INTO config VALUES('ultimo_diario',?)",
                           (ahora.isoformat(timespec="seconds"),))
            return audio
        raise RuntimeError("Audio pendiente")
    return None


async def prueba():
    """El atajo fuera de horario solo recibe una muestra sin contenido personal."""
    async with _generando:
        with almacen().db() as db:
            fila = db.execute("SELECT valor FROM config WHERE nombre='prueba_diaria'").fetchone()
        if fila:
            return fila[0]
        audio = await TTSService().mp3("Conexión con Jarvis confirmada. Esta es una prueba de sonido.")
        with almacen().db() as db:
            db.execute("INSERT OR REPLACE INTO config VALUES('prueba_diaria',?)", (audio,))
        return audio
