"""API privada y revisiones independientes para no bloquear los recordatorios."""
import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from services.alert_service import Ajustes, CDMX, almacen, local
from services import push_service as push
from services import daily_service as diario
from services.context_service import cambios_agenda

router = APIRouter()


def revisar():
    servicio = almacen()
    servicio.revisar_pendientes(local())
    diario.publicar(local())
    push.entregar(servicio)


async def repetir(funcion, intervalo):
    while True:
        try:
            await asyncio.to_thread(funcion)
        except Exception as exc:
            logging.warning("Error al revisar avisos (%s): %s", funcion.__name__, type(exc).__name__)
        await asyncio.sleep(intervalo)


@asynccontextmanager
async def ciclo(app):
    def trafico():
        almacen().revisar_fuente("trafico", app.state.rutina, local())

    def recuperacion():
        almacen().revisar_fuente("recuperacion", app.state.rutina, local())

    def cruces():
        cambios_agenda(almacen(), app.state.rutina.calendar, local())

    tareas = [asyncio.create_task(repetir(f, segundos))
              for f, segundos in [(revisar, 20), (trafico, 40), (recuperacion, 60), (cruces, 300)]]
    tareas.append(asyncio.create_task(diario.ciclo(app.state.rutina)))
    try:
        yield
    finally:
        for tarea in tareas:
            tarea.cancel()
        await asyncio.gather(*tareas, return_exceptions=True)


class Pendiente(BaseModel):
    titulo: str = Field(min_length=1, max_length=180)
    vence: str | None = Field(default=None, pattern=r"^\d{4}-\d\d-\d\dT\d\d:\d\d$")


class Edicion(Pendiente):
    anterior: str = Field(min_length=1, max_length=180)
    aviso_anterior: int | None = Field(ge=0, le=2**53-1)


class Cambio(BaseModel):
    accion: Literal["completar", "reabrir", "posponer"]


class Suscripcion(BaseModel):
    endpoint: str = Field(max_length=4096)
    p256dh: str = Field(max_length=100)
    auth: str = Field(max_length=32)


@router.get("/avisos")
def bandeja():
    servicio = almacen()
    diario.publicar(local())
    return {"rutinas":diario.estado(), **servicio.bandeja(), "pendientes": servicio.pendientes(), "publica": push.publica(servicio)}


@router.post("/avisos/ajustes")
def guardar(datos: Ajustes):
    if datos.silencio and datos.desde == datos.hasta:
        raise HTTPException(422, "Elige dos horas distintas para el silencio.")
    almacen().configurar(datos)
    return {"ok": True}


@router.post("/avisos/{identificador}/leer")
def leer(identificador: int):
    almacen().leer(identificador)
    return {"ok": True}


@router.post("/pendientes")
def crear(datos: Pendiente):
    try:
        fecha = datetime.fromisoformat(datos.vence).replace(tzinfo=CDMX) if datos.vence else None
    except ValueError:
        raise HTTPException(422, "Fecha inválida.")
    try:
        return {"id": almacen().crear(datos.titulo, fecha)}
    except ValueError as exc:
        raise HTTPException(422, str(exc))


@router.put("/pendientes/{clave}")
def editar(clave: str, datos: Edicion):
    titulo = " ".join(datos.titulo.split())
    if not titulo:
        raise HTTPException(422, "Escribe el título de la tarea.")
    try:
        fecha = datetime.fromisoformat(datos.vence).replace(tzinfo=CDMX) if datos.vence else None
    except ValueError:
        raise HTTPException(422, "Fecha inválida.")
    vence = int(fecha.timestamp()) if fecha else None
    # Un aviso de voz puede incluir segundos que el selector de minutos no muestra.
    if vence is not None and datos.aviso_anterior is not None and vence // 60 == datos.aviso_anterior // 60:
        vence = datos.aviso_anterior
    if vence is not None and vence != datos.aviso_anterior and vence <= local().timestamp():
        raise HTTPException(422, "Elige una hora futura de Ciudad de México.")
    with almacen().db() as db:
        cambio = db.execute(
            "UPDATE tareas SET titulo=?,vence=? WHERE id=? AND hecha=0 AND titulo=? AND vence IS ?",
            (titulo, vence, clave, datos.anterior, datos.aviso_anterior))
        if not cambio.rowcount:
            raise HTTPException(409, "La tarea cambió. Actualiza la lista antes de volver a editarla.")
        if vence != datos.aviso_anterior:
            db.execute("DELETE FROM avisos WHERE clave IN (?,?)", (clave, "cruce-" + clave))
        else:
            db.execute("UPDATE avisos SET titulo=? WHERE clave=? AND tipo='pendiente'", (titulo, clave))
    return {"ok": True}


@router.patch("/pendientes/{clave}")
def cambiar(clave: str, datos: Cambio):
    if not almacen().cambiar(clave, datos.accion):
        raise HTTPException(409, "El pendiente cambió. Actualiza la lista.")
    return {"ok": True}


@router.delete("/pendientes/{clave}")
def borrar(clave: str):
    return {"ok": almacen().cambiar(clave, "eliminar")}


@router.post("/avisos/dispositivos")
def activar(datos: Suscripcion):
    try:
        return {"id": push.registrar(almacen(), **datos.model_dump())}
    except ValueError:
        raise HTTPException(422, "No reconozco la suscripción de este navegador.")


@router.delete("/avisos/dispositivos/{identificador}")
def desactivar(identificador: str):
    push.quitar(almacen(), identificador)
    return {"ok": True}


@router.post("/avisos/dispositivos/{identificador}/prueba")
def prueba(identificador: str):
    servicio = almacen()
    with servicio.db() as db:
        row = db.execute("SELECT datos FROM dispositivos WHERE id=?", (identificador,)).fetchone()
    if not row:
        raise HTTPException(404, "Activa las notificaciones en este dispositivo.")
    resultado = push.enviar(servicio, row[0], 60)
    if resultado == "caducado":
        push.quitar(servicio, identificador)
    if resultado != "ok":
        raise HTTPException(502, "El proveedor no aceptó la prueba. Vuelve a activar los avisos.")
    return {"ok": True}
