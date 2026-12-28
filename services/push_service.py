"""Notificaciones web genéricas. El contenido privado sólo se consulta con sesión."""
import base64
import hashlib
import json
import os
import re

import requests
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from py_vapid import Vapid
from pywebpush import WebPushException, webpush

from services.alert_service import local


class SinRedireccion(requests.Session):
    def request(self, *args, **kwargs):
        kwargs["allow_redirects"] = False
        return super().request(*args, **kwargs)


def claves(avisos):
    with avisos.db() as db:
        row = db.execute("SELECT valor FROM config WHERE nombre='vapid'").fetchone()
        if row:
            return Vapid.from_pem(row[0])
        par = Vapid()
        par.generate_keys()
        db.execute("INSERT INTO config VALUES('vapid',?)", (par.private_pem(),))
        return par


def publica(avisos):
    raw = claves(avisos).public_key.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def registrar(avisos, endpoint, p256dh, auth):
    if not re.fullmatch(
        r"https://(?:web\.push\.apple\.com|fcm\.googleapis\.com|updates\.push\.services\.mozilla\.com"
        r"|[a-z0-9.-]+\.notify\.windows\.com)/[A-Za-z0-9_:/?&=.%+~-]+", endpoint
    ):
        raise ValueError("Servicio de notificaciones no compatible.")
    if not re.fullmatch(r"[\w-]{87}", p256dh, re.ASCII) or not re.fullmatch(r"[\w-]{22}", auth, re.ASCII):
        raise ValueError("Suscripción inválida.")
    ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), base64.urlsafe_b64decode(p256dh + "="))
    datos = json.dumps({"endpoint": endpoint, "keys": {"p256dh": p256dh, "auth": auth}})
    identificador = hashlib.sha256(endpoint.encode()).hexdigest()
    with avisos.db() as db:
        db.execute("""INSERT INTO dispositivos VALUES(?,?)
            ON CONFLICT(id) DO UPDATE SET datos=excluded.datos""", (identificador, datos))
    return identificador


def quitar(avisos, identificador):
    with avisos.db() as db:
        db.execute("DELETE FROM dispositivos WHERE id=?", (identificador,))


def enviar(avisos, datos, ttl=300):
    dominio = os.getenv("RAILWAY_PUBLIC_DOMAIN") or "web-production-d6223.up.railway.app"
    with SinRedireccion() as cliente:
        try:
            webpush(subscription_info=json.loads(datos), data='{"tipo":"avisos"}',
                    vapid_private_key=claves(avisos), vapid_claims={"sub": "https://" + dominio},
                    ttl=ttl, timeout=8, requests_session=cliente)
            return "ok"
        except WebPushException as exc:
            if getattr(exc.response, "status_code", None) in (404, 410):
                return "caducado"
        except (requests.RequestException, ValueError):
            pass
    return "error"


def entregar(avisos):
    ahora = local()
    ts = int(ahora.timestamp())
    with avisos.db() as db:
        silencio = avisos.ajustes(db).silenciado(ahora)
        # Solo los dos horarios elegidos pueden avisar durante el silencio.
        db.execute("DELETE FROM cola WHERE aviso IN (SELECT id FROM avisos WHERE tipo='diario' AND creado<=?)",
                   (ts-600,))
        filas = db.execute("""SELECT d.id, d.datos, c.aviso, a.expira
            FROM dispositivos d JOIN cola c ON d.id=c.dispositivo JOIN avisos a ON a.id=c.aviso
            WHERE a.leido=0 AND a.expira>? AND c.proximo<=? AND c.intento<4
            AND (?=0 OR a.tipo='diario')""", (ts, ts, silencio)).fetchall()
    grupos = {}
    for fila in filas:
        grupos.setdefault(fila["id"], []).append(fila)
    for identificador, lote in grupos.items():
        ttl = min(300, min(f["expira"] for f in lote) - ts)
        resultado = enviar(avisos, lote[0]["datos"], ttl)
        if resultado == "caducado":
            quitar(avisos, identificador)
            continue
        with avisos.db() as db:
            for fila in lote:
                args = (identificador, fila["aviso"])
                if resultado == "ok":
                    db.execute("DELETE FROM cola WHERE dispositivo=? AND aviso=?", args)
                else:
                    db.execute("""UPDATE cola SET intento=intento+1, proximo=? + 120*(intento+1)
                        WHERE dispositivo=? AND aviso=?""", (ts, *args))
