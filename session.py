"""Contexto efímero por sesión. El navegador sólo recibe un identificador firmado."""
import secrets
import time
from collections import deque
from contextvars import ContextVar
from dataclasses import dataclass, field
from threading import RLock


@dataclass
class Conversacion:
    actividad: float = field(default_factory=time.monotonic)
    turnos: deque = field(default_factory=lambda: deque(maxlen=8))
    ultimo_modulo: str | None = None
    ultima_accion: str | None = None
    paneles: dict = field(default_factory=dict)
    pendientes: dict = field(default_factory=dict)
    correos: tuple = ()
    lista_id: str = ""
    conduciendo: bool = False


_sesiones = {}
_lock = RLock()
_actual = ContextVar("conversacion", default=None)
_INACTIVIDAD = 30 * 60


def seleccionar(sid, crear=True, renovar=True):
    ahora = time.monotonic()
    with _lock:
        for clave, sesion in list(_sesiones.items()):
            if ahora - sesion.actividad > _INACTIVIDAD:
                del _sesiones[clave]
        if not crear and sid not in _sesiones:
            return None
        if sid not in _sesiones and len(_sesiones) >= 32:
            del _sesiones[min(_sesiones, key=lambda k: _sesiones[k].actividad)]
        sesion = _sesiones.setdefault(sid, Conversacion())
        if renovar:
            sesion.actividad = ahora
        return _actual.set(sesion)


def cerrar_navegadores():
    with _lock:
        for sid in list(_sesiones):
            if sid != "atajos":
                del _sesiones[sid]


def cerrar(sid):
    with _lock:
        _sesiones.pop(sid, None)


def liberar(token):
    _actual.reset(token)


def _sesion():
    if _actual.get() is None:
        seleccionar("local")
    return _actual.get()


def limpiar(todas=False):
    with _lock:
        for sesion in list(_sesiones.values()) if todas else [_sesion()]:
            sesion.turnos.clear()
            sesion.pendientes.clear()
            sesion.paneles.clear()
            sesion.correos = ()
            sesion.lista_id = ""
            sesion.conduciendo = False
            sesion.ultimo_modulo = sesion.ultima_accion = None


def registrar_panel(tipo, datos):
    with _lock:
        if datos is None:
            _sesion().paneles.pop(tipo, None)
        else:
            _sesion().paneles[tipo] = (time.monotonic(), datos)


def paneles_recientes():
    with _lock:
        ahora = time.monotonic()
        return {k: datos for k, (marca, datos) in _sesion().paneles.items() if 0 <= ahora - marca < 300}


def actualizar_estado(modulo, accion):
    with _lock:
        sesion = _sesion()
        sesion.ultimo_modulo = modulo
        sesion.ultima_accion = accion


def recordar_turno(usuario, respuesta):
    with _lock:
        _sesion().turnos.append({
            "usuario": usuario[:800],
            "jarvis": respuesta[:1600],
        })


def obtener_contexto():
    with _lock:
        sesion = _sesion()
        return {
            "ultimo_modulo": sesion.ultimo_modulo,
            "ultima_accion": sesion.ultima_accion,
            "turnos": list(sesion.turnos),
            "conduciendo": sesion.conduciendo,
        }


def preparar_accion(texto, acciones):
    if not acciones:
        return None
    with _lock:
        pendientes = _sesion().pendientes
        if len(pendientes) >= 10:
            pendientes.pop(next(iter(pendientes)))
        clave = secrets.token_urlsafe(24)
        pendientes[clave] = (time.monotonic(), texto, acciones)
        return clave


def consumir_accion(clave, texto):
    with _lock:
        pendientes = _sesion().pendientes
        # Compatibilidad con Atajos que sólo devuelven el texto del resumen.
        if not clave and texto:
            clave = next((k for k, v in reversed(pendientes.items()) if v[1] == texto), None)
        dato = pendientes.pop(clave, None)
        return dato[2] if dato and time.monotonic() - dato[0] < 300 else []


def usar_conduccion(activo):
    with _lock:
        _sesion().conduciendo = activo


def guardar_lista(ids=()):
    """Sólo IDs en orden visual, nunca los cuerpos del correo."""
    with _lock:
        sesion = _sesion()
        sesion.correos = tuple(ids)
        sesion.lista_id = secrets.token_urlsafe(16) if sesion.correos else ""
        return sesion.lista_id


def correo_por_numero(numero, lista_id=None):
    with _lock:
        sesion = _sesion()
        if lista_id is not None and lista_id != sesion.lista_id:
            return None
        if type(numero) is not int or not 1 <= numero <= len(sesion.correos):
            return None
        return sesion.correos[numero - 1]
