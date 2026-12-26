"""Acceso para un único propietario y gestión explícita de recuerdos."""
import os
import secrets

from dotenv import load_dotenv
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

import session
from services.memory_service import MemoryService
from services.preference_service import guardar_ajuste, orden_personal

load_dotenv()
router = APIRouter()
memoria = MemoryService()
clave = os.getenv("JARVIS_ACCESS_KEY", "").strip().encode()
if len(clave) < 32:
    raise RuntimeError("Configura JARVIS_ACCESS_KEY con una clave aleatoria de 32 caracteres o más.")

publicas = {"/", "/privacy", "/terms", "/acceso", "/web"}


async def acceso_privado(request: Request, call_next):
    ruta = request.url.path
    # Estas dos rutas comprueban siempre la clave limitada de CarPlay en el propio handler.
    coche = request.method == "POST" and ruta in {"/car/conectar", "/car/desconectar"}
    publica = ruta in publicas or ruta.startswith("/web/") or coche
    sid = request.session.get("sid")
    header = request.headers.get("authorization", "")
    if header.startswith("Bearer ") and secrets.compare_digest(header[7:].encode(), clave):
        sid = "atajos"
    if not publica and not sid:
        return JSONResponse({"detail": "Acceso privado."}, status_code=401)
    if request.method not in {"GET", "HEAD"} and request.headers.get("sec-fetch-site") == "cross-site":
        return JSONResponse({"detail": "Origen no permitido."}, status_code=403)
    token = session.seleccionar(sid, crear=sid == "atajos", renovar=ruta not in {"/avisos", "/contexto"}) if sid and not publica else None
    if not publica and token is None:
        return JSONResponse({"detail": "Sesión vencida."}, status_code=401)
    try:
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Content-Type-Options"] = "nosniff"
        if ruta.startswith("/web/"):
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; "
                "media-src 'self' blob:; object-src 'none'; "
                "base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
            )
        return response
    finally:
        if token is not None:
            session.liberar(token)


class Acceso(BaseModel):
    clave: str = Field(max_length=512)


@router.post("/acceso")
def entrar(datos: Acceso, request: Request):
    if not secrets.compare_digest(datos.clave.encode(), clave):
        raise HTTPException(401, "Clave incorrecta.")
    session.cerrar(request.session.get("sid"))
    request.session.clear()
    sid = secrets.token_urlsafe(32)
    session.liberar(session.seleccionar(sid))
    request.session["sid"] = sid
    return {"ok": True}


@router.post("/salir")
def salir(request: Request):
    session.limpiar()
    session.cerrar(request.session.get("sid"))
    request.session.clear()
    return {"ok": True}


@router.get("/sesion")
def perfil():
    return {
        "nombre": os.getenv("JARVIS_USER_NAME", "Javier").strip() or "Javier",
        "turnos": session.obtener_contexto()["turnos"],
    }


@router.delete("/conversacion")
def reiniciar():
    session.limpiar()
    return {"ok": True}


class Recuerdo(BaseModel):
    preferencia: bool = False
    contenido: str = Field(min_length=1, max_length=800)


@router.get("/memoria")
def listar():
    return memoria.listar()


@router.post("/memoria")
def guardar(datos: Recuerdo):
    if not datos.contenido.strip():
        raise HTTPException(422, "Escribe un recuerdo.")
    if datos.preferencia:
        orden = orden_personal(datos.contenido)
        if orden and orden["accion"] == "ajustar":
            try:
                return guardar_ajuste(memoria, orden["parametros"])
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc
    return memoria.guardar(datos.contenido, categoria="preferencias" if datos.preferencia else "personal")


@router.delete("/memoria/{identificador}")
def olvidar(identificador: str):
    if not memoria.eliminar(identificador):
        raise HTTPException(404, "Este recuerdo ya no existe.")
    session.limpiar(todas=True)
    return {"ok": True}
