"""Acceso web del propietario. Los códigos de vinculación nunca abren una sesión."""
import hashlib
import hmac
import json
import os
import secrets
import time
from threading import Lock
from urllib.parse import urlsplit

import webauthn
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field, SecretStr
from webauthn.helpers import base64url_to_bytes
from webauthn.helpers.structs import (
    AuthenticatorAttachment, AuthenticatorSelectionCriteria, PublicKeyCredentialDescriptor,
    ResidentKeyRequirement, UserVerificationRequirement,
)

import personal
import session
from services.alert_service import almacen

router = APIRouter(prefix="/acceso")
ORIGEN = os.environ.get("JARVIS_ORIGIN", "https://web-production-d6223.up.railway.app").rstrip("/")
RP = urlsplit(ORIGEN).hostname
DISPOSITIVO = "__Host-jarvis-vinculo"
RETO = "__Host-jarvis-reto"
VIGENCIA = 365 * 86400
_hasher = PasswordHasher()
_retos = {}
_lock = Lock()


class Acceso(BaseModel):
    clave: SecretStr = Field(max_length=512)


class Codigo(BaseModel):
    pin: SecretStr


def digest(valor):
    return hashlib.sha256(valor.encode()).digest()


def secreto(pin):
    if len(pin) != 4 or not pin.isascii() or not pin.isdigit():
        raise HTTPException(400, "El PIN debe tener cuatro dígitos.")
    # La base de datos por sí sola no basta para comprobar un PIN corto.
    pepper = os.environ["SESSION_SECRET"].encode()
    return hmac.digest(pepper, b"jarvis-pin-v1:" + pin.encode(), "sha256")


def obtener(db, clave):
    dato = db.execute("SELECT valor FROM config WHERE nombre=?", (clave,)).fetchone()
    return dato[0] if dato else None


def cookie(respuesta, nombre, valor, segundos):
    respuesta.set_cookie(nombre, valor, max_age=segundos, secure=True, httponly=True,
                         samesite="strict", path="/")


def dispositivo(request):
    return digest(request.cookies.get(DISPOSITIVO, ""))


def vincular(db, request, response):
    clave = secrets.token_urlsafe(32)
    db.execute("DELETE FROM accesos WHERE vence<=? OR id=?", (time.time(), dispositivo(request)))
    db.execute("INSERT INTO accesos(id,vence) VALUES(?,?)", (digest(clave), time.time()+VIGENCIA))
    cookie(response, DISPOSITIVO, clave, VIGENCIA)


def iniciar(request):
    session.cerrar(request.session.get("sid"))
    request.session.clear()
    sid = secrets.token_urlsafe(32)
    session.liberar(session.seleccionar(sid))
    request.session["sid"] = sid
    return {"ok": True}


@router.post("/configurar")
def activar(datos: Codigo, request: Request):
    # Inicialización única del propietario. Nunca acepta una sesión de navegador.
    if not secrets.compare_digest(request.headers.get("authorization", "").encode(), b"Bearer " + personal.clave):
        raise HTTPException(403, "Se requiere la clave de administración.")
    with almacen().db() as db:
        if obtener(db, "pin_verificador"):
            raise HTTPException(409, "Ya está configurado.")
        verificador = _hasher.hash(secreto(datos.pin.get_secret_value()))
        codigo = secrets.token_urlsafe(24)
        db.executemany("INSERT INTO config VALUES(?,?)", [
            ("pin_verificador", verificador), ("usuario_fido", secrets.token_bytes(32)),
            ("activacion", digest(codigo)), ("activacion_vence", time.time()+7*86400)])
    session.cerrar_navegadores()
    return {"activacion": codigo}


@router.get("/estado")
def estado(request: Request):
    with almacen().db() as db:
        conocido = db.execute("SELECT 1 FROM accesos WHERE id=? AND vence>?",
                              (dispositivo(request), time.time())).fetchone()
        return {"activo": bool(obtener(db, "pin_verificador")), "vinculado": bool(conocido),
                "sesion": bool(request.session.get("sid"))}


@router.post("")
def vinculo(datos: Acceso, request: Request, response: Response):
    valor = datos.clave.get_secret_value()
    propietario = secrets.compare_digest(valor.encode(), personal.clave)
    with almacen().db() as db:
        if not obtener(db, "pin_verificador"):
            if not propietario:
                raise HTTPException(401, "Clave incorrecta.")
            return iniciar(request)
        if not propietario:
            codigo = obtener(db, "activacion")
            if not codigo or not secrets.compare_digest(digest(valor), codigo) or obtener(db, "activacion_vence") <= time.time():
                raise HTTPException(401, "Código de vinculación inválido o vencido.")
            db.execute("DELETE FROM config WHERE nombre IN ('activacion','activacion_vence')")
        vincular(db, request, response)
    return {"vinculado": True}


@router.post("/pin")
def desbloquear(datos: Codigo, request: Request):
    valor = secreto(datos.pin.get_secret_value())
    clave = dispositivo(request)
    # El bloqueo y la comprobación son atómicos incluso con peticiones paralelas.
    with almacen().db() as db:
        fila = db.execute("SELECT fallos FROM accesos WHERE id=? AND vence>?", (clave, time.time())).fetchone()
        if not fila:
            raise HTTPException(403, "Primero vincula este dispositivo.")
        try:
            correcto = _hasher.verify(obtener(db, "pin_verificador"), valor)
        except VerifyMismatchError:
            correcto = False
        if correcto:
            db.execute("UPDATE accesos SET fallos=0 WHERE id=?", (clave,))
        elif fila[0] >= 4:
            db.execute("DELETE FROM accesos WHERE id=?", (clave,))
        else:
            db.execute("UPDATE accesos SET fallos=fallos+1 WHERE id=?", (clave,))
    if not correcto:
        if fila[0] >= 4:
            raise HTTPException(403, "PIN bloqueado. Usa tu llave de acceso o vuelve a vincular el dispositivo.")
        raise HTTPException(401, f"PIN incorrecto. Intentos restantes: {4-fila[0]}.")
    with almacen().db() as db:
        sugerir = not db.execute("SELECT 1 FROM llaves LIMIT 1").fetchone()
    return {**iniciar(request), "sugerir": sugerir}


@router.delete("/dispositivo")
def desvincular(request: Request, response: Response):
    with almacen().db() as db:
        db.execute("DELETE FROM accesos WHERE id=?", (dispositivo(request),))
    response.delete_cookie(DISPOSITIVO, path="/", secure=True, httponly=True, samesite="strict")
    session.cerrar(request.session.get("sid"))
    request.session.clear()
    return {"ok": True}


def origen_seguro(request):
    if request.headers.get("origin") != ORIGEN or not RP:
        raise HTTPException(403, "Abre Jarvis desde su dirección habitual.")


def propietario_web(request):
    if not request.session.get("sid") or request.headers.get("authorization"):
        raise HTTPException(403, "Entra en la aplicación para registrar la llave.")


def reto(request, response, registro):
    origen_seguro(request)
    if registro:
        propietario_web(request)
    with almacen().db() as db:
        usuario = obtener(db, "usuario_fido")
        if not usuario:
            raise HTTPException(409, "Acceso rápido sin configurar.")
        if registro:
            actuales = [PublicKeyCredentialDescriptor(id=r[0]) for r in db.execute("SELECT id FROM llaves")]
            opciones = webauthn.generate_registration_options(
                rp_id=RP, rp_name="Jarvis personal", user_name="Propietario", user_id=usuario,
                exclude_credentials=actuales,
                authenticator_selection=AuthenticatorSelectionCriteria(
                    authenticator_attachment=AuthenticatorAttachment.PLATFORM,
                    resident_key=ResidentKeyRequirement.REQUIRED, require_resident_key=True,
                    user_verification=UserVerificationRequirement.REQUIRED))
        else:
            opciones = webauthn.generate_authentication_options(
                rp_id=RP, user_verification=UserVerificationRequirement.REQUIRED)
    llave = secrets.token_urlsafe(32)
    with _lock:
        ahora = time.monotonic()
        for k in list(_retos):
            if _retos[k][0] < ahora:
                del _retos[k]
        if len(_retos) >= 512:
            raise HTTPException(429, "Espera un momento y vuelve a intentar.")
        _retos[llave] = (ahora+120, registro, request.session.get("sid"), opciones.challenge)
    cookie(response, RETO, llave, 120)
    return json.loads(webauthn.options_to_json(opciones))


def consumir(request, registro):
    origen_seguro(request)
    if registro:
        propietario_web(request)
    with _lock:
        dato = _retos.pop(request.cookies.get(RETO), None)
    if not dato or dato[0] < time.monotonic() or dato[1] != registro or dato[2] != request.session.get("sid"):
        raise HTTPException(401, "La verificación venció. Inténtalo de nuevo.")
    return dict(expected_challenge=dato[3], expected_rp_id=RP, expected_origin=ORIGEN,
                require_user_verification=True)


@router.post("/registro/opciones")
def preparar_registro(request: Request, response: Response):
    return reto(request, response, True)


@router.post("/registro")
def registrar(datos: dict, request: Request):
    opciones = consumir(request, True)
    try:
        verificado = webauthn.verify_registration_response(credential=datos, **opciones)
    except Exception:
        raise HTTPException(400, "No pude validar la llave de acceso.")
    with almacen().db() as db:
        db.execute("INSERT OR IGNORE INTO llaves VALUES(?,?,?)",
                   (verificado.credential_id, verificado.credential_public_key, verificado.sign_count))
    return {"ok": True}


@router.post("/llave/opciones")
def preparar_entrada(request: Request, response: Response):
    return reto(request, response, False)


@router.post("/llave")
def entrar_con_llave(datos: dict, request: Request, response: Response):
    opciones = consumir(request, False)
    with almacen().db() as db:
        try:
            identificador = base64url_to_bytes(datos["rawId"])
            usuario = base64url_to_bytes(datos["response"]["userHandle"])
            fila = db.execute("SELECT publica,contador FROM llaves WHERE id=?", (identificador,)).fetchone()
            if not fila or not secrets.compare_digest(usuario, obtener(db, "usuario_fido")):
                raise ValueError
            verificado = webauthn.verify_authentication_response(
                credential=datos, credential_public_key=fila[0], credential_current_sign_count=fila[1], **opciones)
        except Exception:
            raise HTTPException(401, "No pude verificar esta llave de acceso.")
        db.execute("UPDATE llaves SET contador=? WHERE id=?", (verificado.new_sign_count, identificador))
        vincular(db, request, response)
    return iniciar(request)
