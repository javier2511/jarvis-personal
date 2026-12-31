"""Pendientes y avisos privados de un solo propietario. Horarios de Ciudad de México."""
import math
import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field
from zoneinfo import ZoneInfo

CDMX = ZoneInfo("America/Mexico_City")
Hora = Annotated[str, Field(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")]


class Ajustes(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    cruces: bool = False
    trafico: bool = False
    llegada: Hora = "09:00"
    dias: list[Annotated[int, Field(ge=0, le=6)]] = Field(default_factory=lambda: list(range(5)), min_length=1, max_length=7)
    margen: int = Field(default=10, ge=0, le=45)
    recuperacion: bool = False
    lectura: Hora = "08:00"
    silencio: bool = True
    desde: Hora = "22:00"
    hasta: Hora = "07:00"

    def silenciado(self, ahora):
        hora = ahora.strftime("%H:%M")
        if not self.silencio:
            return False
        if self.desde < self.hasta:
            return self.desde <= hora < self.hasta
        return hora >= self.desde or hora < self.hasta


def local():
    return datetime.now(CDMX)


def a_las(fecha, hora):
    return datetime.fromisoformat(f"{fecha}T{hora}").replace(tzinfo=CDMX)


def recomendacion(registro, ahora):
    if not registro or registro.get("score_state") != "SCORED":
        return None
    try:
        marca = datetime.fromisoformat(registro["created_at"])
        if not marca.tzinfo or marca.astimezone(CDMX).date() != ahora.date() or marca > ahora:
            return None
        valor = float(registro["score"]["recovery_score"])
        if not 0 <= valor <= 100:
            return None
    except (KeyError, ValueError, TypeError):
        return None
    if valor <= 33:
        consejo = "Prioriza el descanso. Si te apetece moverte, prueba una caminata tranquila."
    elif valor < 67:
        consejo = "Empieza con movilidad y mantén un ritmo cómodo. Ajusta el esfuerzo según cómo te sientas."
    else:
        consejo = "Si te sientes bien, aprovecha para hacer tu sesión habitual. Empieza con un buen calentamiento."
    return f"Recuperación del {valor:g} %", consejo


class Avisos:
    def __init__(self, ruta):
        self.ruta = Path(ruta)
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        self.ruta.touch(mode=0o600, exist_ok=True)
        with self.db() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS config (nombre TEXT PRIMARY KEY, valor BLOB NOT NULL);
                CREATE TABLE IF NOT EXISTS gastos (
                    id TEXT PRIMARY KEY, version INTEGER NOT NULL, fecha TEXT NOT NULL,
                    concepto TEXT NOT NULL, tipo TEXT NOT NULL, pago TEXT NOT NULL,
                    total INTEGER NOT NULL CHECK(total>0), categoria TEXT NOT NULL,
                    mi_parte INTEGER, parte INTEGER NOT NULL, saldo INTEGER NOT NULL);
                CREATE INDEX IF NOT EXISTS gastos_fecha ON gastos(fecha);
                CREATE TABLE IF NOT EXISTS diarios (
                    clave TEXT PRIMARY KEY, turno TEXT NOT NULL, cita INTEGER NOT NULL,
                    texto TEXT NOT NULL, audio BLOB, reintento INTEGER DEFAULT 0, intentos INTEGER DEFAULT 0);
                CREATE TABLE IF NOT EXISTS accesos (
                    id BLOB PRIMARY KEY, vence REAL NOT NULL, fallos INTEGER NOT NULL DEFAULT 0);
                CREATE TABLE IF NOT EXISTS llaves (
                    id BLOB PRIMARY KEY, publica BLOB NOT NULL, contador INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS notas (
                    id TEXT PRIMARY KEY, texto TEXT NOT NULL, modificada INTEGER NOT NULL,
                    fijada INTEGER NOT NULL DEFAULT 0, version INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS tareas (
                    id TEXT PRIMARY KEY, titulo TEXT NOT NULL, vence INTEGER, hecha INTEGER DEFAULT 0);
                CREATE TABLE IF NOT EXISTS avisos (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, clave TEXT UNIQUE, tipo TEXT,
                    titulo TEXT, texto TEXT, creado INTEGER, expira INTEGER, leido INTEGER DEFAULT 0);
                CREATE TABLE IF NOT EXISTS dispositivos (id TEXT PRIMARY KEY, datos TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS cola (
                    dispositivo TEXT REFERENCES dispositivos(id) ON DELETE CASCADE,
                    aviso INTEGER REFERENCES avisos(id) ON DELETE CASCADE,
                    intento INTEGER DEFAULT 0, proximo INTEGER DEFAULT 0,
                    PRIMARY KEY(dispositivo, aviso));
            """)

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.ruta, timeout=5)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys=ON")
            with db:
                db.execute("BEGIN IMMEDIATE")
                yield db
        finally:
            db.close()

    @staticmethod
    def ajustes(db):
        row = db.execute("SELECT valor FROM config WHERE nombre='ajustes'").fetchone()
        return Ajustes.model_validate_json(row[0]) if row else Ajustes()

    def configurar(self, datos):
        with self.db() as db:
            anterior = self.ajustes(db)
            db.execute("INSERT OR REPLACE INTO config VALUES('ajustes',?)", (datos.model_dump_json(),))
            if not datos.cruces:
                db.execute("DELETE FROM avisos WHERE tipo='cruces'")
            for tipo in ("trafico", "recuperacion"):
                cambio_ruta = tipo == "trafico" and any(
                    getattr(datos, campo) != getattr(anterior, campo)
                    for campo in ("llegada", "margen", "dias")
                )
                if tipo == "trafico" and (not datos.trafico or cambio_ruta):
                    db.execute("DELETE FROM config WHERE nombre IN ('salida','meta')")
                if not getattr(datos, tipo) or cambio_ruta:
                    db.execute("DELETE FROM avisos WHERE tipo=?", (tipo,))
                if cambio_ruta or getattr(anterior, tipo) != getattr(datos, tipo) or (
                    tipo == "recuperacion" and anterior.lectura != datos.lectura
                ):
                    db.execute("DELETE FROM config WHERE nombre=?", (tipo,))

    def crear(self, titulo, vence=None):
        titulo = " ".join(titulo.split())
        if not 1 <= len(titulo) <= 180:
            raise ValueError("Escribe un pendiente de hasta 180 caracteres.")
        if vence and (not vence.tzinfo or vence <= local()):
            raise ValueError("Elige una hora futura de Ciudad de México.")
        clave = uuid.uuid4().hex
        with self.db() as db:
            db.execute("INSERT INTO tareas(id,titulo,vence) VALUES(?,?,?)",
                       (clave, titulo, int(vence.timestamp()) if vence else None))
        return clave

    def adelantar(self, clave, vence, nueva):
        with self.db() as db:
            if not local().timestamp() < nueva < vence:
                return False
            cambio = db.execute("UPDATE tareas SET vence=? WHERE id=? AND vence=? AND hecha=0",
                                (nueva, clave, vence))
            if cambio.rowcount:
                db.execute("DELETE FROM avisos WHERE clave IN (?,?)", (clave, "cruce-" + clave))
            return bool(cambio.rowcount)

    def cambiar(self, clave, accion):
        with self.db() as db:
            if accion == "eliminar":
                cambio = db.execute("DELETE FROM tareas WHERE id=?", (clave,))
            elif accion == "posponer":
                nueva = local() + timedelta(minutes=15)
                cambio = db.execute("UPDATE tareas SET vence=? WHERE id=? AND hecha=0 AND vence<=?",
                                    (int(nueva.timestamp()), clave, int(local().timestamp())))
            elif accion == "completar":
                cambio = db.execute("UPDATE tareas SET hecha=1 WHERE id=?", (clave,))
            elif accion == "reabrir":
                cambio = db.execute("UPDATE tareas SET hecha=0, vence=NULL WHERE id=? AND hecha=1", (clave,))
            else:
                raise ValueError("Acción desconocida.")
            if cambio.rowcount:
                db.execute("DELETE FROM avisos WHERE clave IN (?,?)", (clave, "cruce-" + clave))
            return bool(cambio.rowcount)

    def pendientes(self):
        with self.db() as db:
            return [dict(row) for row in db.execute(
                "SELECT * FROM tareas ORDER BY hecha, vence IS NULL, vence, rowid DESC")]

    def bandeja(self):
        ahora = int(local().timestamp())
        with self.db() as db:
            mensajes = [dict(row) for row in db.execute(
                "SELECT * FROM avisos WHERE expira>? ORDER BY leido, creado DESC, id DESC", (ahora,))]
            return dict(avisos=mensajes, ajustes=self.ajustes(db).model_dump(),
                        dispositivos=[r[0] for r in db.execute("SELECT id FROM dispositivos")],
                        ahora=ahora)

    def leer(self, identificador):
        with self.db() as db:
            db.execute("UPDATE avisos SET leido=1 WHERE id=?", (identificador,))
            db.execute("DELETE FROM cola WHERE aviso=?", (identificador,))

    @staticmethod
    def emitir(db, clave, tipo, titulo, texto, ahora, caducidad):
        nuevo = db.execute("""INSERT OR IGNORE INTO avisos
            (clave,tipo,titulo,texto,creado,expira) VALUES(?,?,?,?,?,?)""",
            (clave, tipo, titulo, texto, int(ahora.timestamp()), int(caducidad.timestamp())))
        if nuevo.rowcount:
            db.execute("INSERT INTO cola(dispositivo,aviso) SELECT id,? FROM dispositivos", (nuevo.lastrowid,))

    def revisar_pendientes(self, ahora):
        ts = int(ahora.timestamp())
        with self.db() as db:
            db.execute("DELETE FROM avisos WHERE expira<=?", (ts,))
            # Los vencidos antiguos siguen en la lista, sin generar avisos cada día.
            for tarea in db.execute("""SELECT * FROM tareas WHERE hecha=0
                    AND vence>? AND vence<=? AND id NOT IN (SELECT clave FROM avisos)""", (ts-86400, ts)):
                vence = datetime.fromtimestamp(tarea["vence"], CDMX)
                self.emitir(db, tarea["id"], "pendiente", tarea["titulo"],
                            f"Programado para las {vence:%H:%M} del {vence:%d/%m}.",
                            ahora, vence + timedelta(days=1))

    def trayecto(self, ahora):
        """Reutiliza la estimación existente sin consultar Google desde la pantalla de inicio."""
        with self.db() as db:
            activo = self.ajustes(db).trafico
            valores = dict(db.execute("SELECT nombre,valor FROM config WHERE nombre IN ('salida','meta')"))
            if activo and valores.get("meta", 0) > ahora.timestamp() and "salida" in valores:
                return activo, tuple(datetime.fromtimestamp(valores[k], CDMX) for k in ("salida", "meta"))
            return activo, None

    def revisar_fuente(self, tipo, rutina, ahora):
        """Reserva una consulta antes de salir a la red. Nunca retiene SQLite durante la consulta."""
        with self.db() as db:
            ajustes = self.ajustes(db)
            if not getattr(ajustes, tipo):
                return
            if tipo == "trafico":
                meta = a_las(ahora.date(), ajustes.llegada)
                if meta <= ahora:
                    meta += timedelta(days=1)
                if meta.weekday() not in ajustes.dias or meta - ahora > timedelta(hours=2):
                    return
                fin = meta
                reintento = ahora + timedelta(minutes=15)
            else:
                meta = a_las(ahora.date(), ajustes.lectura)
                fin = min(meta + timedelta(hours=6), a_las(ahora.date(), "00:00") + timedelta(days=1))
                if not meta <= ahora < fin:
                    return
                reintento = ahora + timedelta(minutes=45)
            clave = f"{tipo}-{meta.date()}"
            proximo = db.execute("SELECT valor FROM config WHERE nombre=?", (tipo,)).fetchone()
            if (proximo and proximo[0] > ahora.timestamp()) or db.execute(
                    "SELECT 1 FROM avisos WHERE clave=?", (clave,)).fetchone():
                return
            db.execute("INSERT OR REPLACE INTO config VALUES(?,?)", (tipo, reintento.timestamp()))

        if tipo == "trafico":
            ruta = rutina.traffic.calcular_ruta(rutina.home_origin, rutina.work_destination)
            minutos = math.ceil(ruta["duracion_segundos"] / 60)
            if minutos <= 0:
                return
            salida = meta - timedelta(minutes=minutos + ajustes.margen)
            alerta = salida - timedelta(minutes=10)
            with self.db() as db:
                if self.ajustes(db) != ajustes:
                    return
                db.executemany("INSERT OR REPLACE INTO config VALUES(?,?)",
                               [("salida", salida.timestamp()), ("meta", meta.timestamp())])
                if ahora < alerta:
                    db.execute("UPDATE config SET valor=min(valor,?) WHERE nombre='trafico'", (alerta.timestamp(),))
                    return
            titulo = f"Sal a las {salida:%H:%M}" if salida > ahora else "Conviene salir ahora"
            texto = (f"Al trabajo en unos {minutos} min. Tu meta es llegar a las {meta:%H:%M} "
                     f"con {ajustes.margen} min de margen.")
            if ahora + timedelta(minutes=minutos) > meta:
                texto += " Con este tráfico podrías llegar tarde."
        else:
            consejo = recomendacion(rutina.whoop.recovery_actual(), ahora)
            if not consejo:
                return
            titulo, texto = consejo
            fin = a_las(ahora.date(), "00:00") + timedelta(days=1)
        with self.db() as db:
            if self.ajustes(db) == ajustes:
                self.emitir(db, clave, tipo, titulo, texto, ahora, fin)


@lru_cache(maxsize=1)
def almacen():
    archivo = Path(os.getenv("JARVIS_MEMORY_PATH", "/app/data/jarvis_memory.json"))
    return Avisos(archivo.with_name("jarvis_alerts.sqlite3"))
