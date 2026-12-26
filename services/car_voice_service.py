"""Saludo ya preparado para Atajos. La credencial del coche no da acceso al asistente."""
import hashlib
import os
import secrets

import session
from services.alert_service import almacen, local
from services.tts_service import PerfilVoz


def saludo():
    nombre = os.getenv("JARVIS_USER_NAME", "Javier").strip().split() or ["Javier"]
    return f"Bienvenido a bordo, {nombre[0][:30]}. Todo listo. Cuando quieras, nos ponemos en marcha."


def identificador(perfil):
    # Renovar la toma original de Verse, que repetía parte del saludo.
    version = "v2" if perfil.voz == "verse" else "v1"
    return f"saludo_{version}_{perfil.voz}_{perfil.ritmo}"


def estado():
    with almacen().db() as db:
        filas = dict(db.execute("""SELECT nombre,valor FROM config
            WHERE nombre IN ('ultimo_auto','conexion_auto','perfil_voz')"""))
        perfil = PerfilVoz.model_validate_json(filas["perfil_voz"]) if "perfil_voz" in filas else PerfilVoz()
        listo = bool(db.execute("SELECT 1 FROM config WHERE nombre=?", (identificador(perfil),)).fetchone())
        enlace = bool(db.execute("SELECT 1 FROM config WHERE nombre='clave_auto'").fetchone())
    return {"perfil": perfil.model_dump(), "frase": saludo(), "listo": listo, "enlazado": enlace,
            "ultimo": filas.get("ultimo_auto"), "evento": filas.get("conexion_auto")}


async def muestra(perfil, tts):
    # Sólo se guardan saludos fijos. Nunca se guardan respuestas de chat o lecturas privadas.
    clave = identificador(perfil)
    with almacen().db() as db:
        fila = db.execute("SELECT valor FROM config WHERE nombre=?", (clave,)).fetchone()
        if fila:
            return fila[0], "guardado"
    motores = set()
    audio = await tts.mp3(saludo(), perfil, motores, verificar=True)
    motor = "realtime" if "realtime" in motores else "respaldo"
    with almacen().db() as db:
        db.execute("INSERT OR IGNORE INTO config VALUES(?,?)", (clave, audio))
        audio = db.execute("SELECT valor FROM config WHERE nombre=?", (clave,)).fetchone()[0]
    return audio, motor


def guardar(perfil):
    with almacen().db() as db:
        if not db.execute("SELECT 1 FROM config WHERE nombre=?", (identificador(perfil),)).fetchone():
            return False
        db.execute("INSERT OR REPLACE INTO config VALUES('perfil_voz',?)", (perfil.model_dump_json(),))
    return True


def emitir_clave():
    clave = secrets.token_urlsafe(32)
    with almacen().db() as db:
        if not db.execute("SELECT 1 FROM config WHERE nombre='perfil_voz'").fetchone():
            return None
        db.execute("DELETE FROM config WHERE nombre IN ('ultimo_auto','conexion_auto')")
        db.execute("INSERT OR REPLACE INTO config VALUES('clave_auto',?)", (hashlib.sha256(clave.encode()).digest(),))
    return clave


def revocar():
    with almacen().db() as db:
        db.execute("DELETE FROM config WHERE nombre IN ('clave_auto','ultimo_auto','conexion_auto')")


def evento(clave, conectar):
    if not clave or len(clave) > 128:
        raise PermissionError
    with almacen().db() as db:
        fila = db.execute("SELECT valor FROM config WHERE nombre='clave_auto'").fetchone()
        if not fila or not secrets.compare_digest(fila[0], hashlib.sha256(clave.encode()).digest()):
            raise PermissionError
        audio = None
        if conectar:
            perfil = PerfilVoz.model_validate_json(db.execute(
                "SELECT valor FROM config WHERE nombre='perfil_voz'").fetchone()[0])
            audio = db.execute("SELECT valor FROM config WHERE nombre=?", (identificador(perfil),)).fetchone()[0]
        db.executemany("INSERT OR REPLACE INTO config VALUES(?,?)", [
            ("ultimo_auto", local().isoformat(timespec="seconds")),
            ("conexion_auto", "conectar" if conectar else "desconectar")])
    token = session.seleccionar("atajos")
    try:
        session.usar_conduccion(conectar)
    finally:
        session.liberar(token)
    return audio
