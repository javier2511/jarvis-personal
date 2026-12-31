"""Libreta privada. Las tareas se consultan desde el mismo almacén que los avisos."""
import re
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from services.alert_service import almacen, local
from services.task_commands import orden_pendiente

router = APIRouter()


class Nota(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    texto: str = Field(min_length=1, max_length=12000)
    version: int = Field(ge=0, le=2**53-1)
    fijada: bool = False


@router.get("/notas")
def libreta():
    servicio = almacen()
    with servicio.db() as db:
        notas = [dict(row) for row in db.execute(
            "SELECT * FROM notas ORDER BY fijada DESC, modificada DESC, rowid DESC")]
    return {"notas": notas, "tareas": servicio.pendientes(), "ahora": int(local().timestamp())}


def conflicto():
    raise HTTPException(409, "La nota cambió. Actualiza la lista antes de volver a editarla.")


@router.put("/notas/{clave}")
def guardar(clave: UUID, datos: Nota):
    ahora = int(local().timestamp() * 1000)
    with almacen().db() as db:
        if datos.version == 0:
            cambio = db.execute(
                "INSERT OR IGNORE INTO notas(id, texto, modificada, fijada, version) VALUES(?,?,?,?,1)",
                (clave.hex, datos.texto, ahora, datos.fijada))
        else:
            cambio = db.execute(
                "UPDATE notas SET texto=?, modificada=?, fijada=?, version=version+1 WHERE id=? AND version=?",
                (datos.texto, ahora, datos.fijada, clave.hex, datos.version))
        if not cambio.rowcount:
            conflicto()
    return {"id": clave.hex, "version": datos.version + 1}


@router.delete("/notas/{clave}")
def borrar(clave: UUID, version: int = Query(ge=1, le=2**53-1)):
    with almacen().db() as db:
        if not db.execute("DELETE FROM notas WHERE id=? AND version=?", (clave.hex, version)).rowcount:
            conflicto()
    return {"ok": True}


def orden(texto):
    frase = re.sub(r"^(?:oye[ ,]+)?(?:jarvis[ ,]+)?(?:por favor[ ,]+)?", "", texto.strip(), flags=re.I)
    ver = re.fullmatch(
        r"(?:(?:abre|ver|muestra|mu[eé]strame|ens[eé][ñn]ame) )?(?:la lista de )?(?:mis |las )?"
        r"(notas y tareas|tareas y notas|notas|tareas|libreta)[.!?]*", frase, re.I)
    if ver:
        filtro = ver[1].lower()
        return {"texto": "Aquí tienes tu lista.", "libreta": filtro if filtro in ("notas","tareas") else "todo"}
    entrada = re.fullmatch(
        r"(?:(?:guarda|crea|escribe|anota|agrega|a[ñn]ade|toma|registra|apunta)(?: una)? |nueva )?"
        r"(nota|tarea)(?:[,:.\s]+(.*))?", frase, re.I | re.S)
    if not entrada:
        return None
    tipo = entrada[1].lower()
    contenido = (entrada[2] or "").strip()
    if not contenido:
        return {"texto": "Escribe lo que quieres guardar.", "libreta": tipo + "s"}
    if tipo == "tarea":
        # Conserva la interpretación de horarios y la validación de Pendientes.
        resultado = orden_pendiente("Agrega un pendiente " + contenido)
        if resultado:
            return {**resultado, "libreta": "tareas"}
        return {"texto": "Escribe lo que quieres hacer.", "libreta": "tareas"}
    if len(contenido) > 12000:
        return {"texto": "La nota supera los 12 000 caracteres.", "libreta": "notas"}
    guardar(uuid4(), Nota(texto=contenido, version=0))
    return {"texto": "Nota guardada.", "libreta": "notas"}
