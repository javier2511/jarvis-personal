"""Registro privado en MXN. Todos los importes y saldos se expresan en centavos."""
import re
from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator

from services.alert_service import almacen, local

router = APIRouter(prefix="/gastos")
CATEGORIAS = ("Comida", "Supermercado", "Casa", "Transporte", "Salidas", "Viajes", "Salud", "Compras", "Otros")
MAXIMO = 999_999_999
MES = r"^[1-9][0-9]{3}-(0[1-9]|1[0-2])$"


class Movimiento(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    version: int = Field(strict=True, ge=0)
    fecha: date
    concepto: str = Field(min_length=1, max_length=100)
    tipo: Literal["personal", "compartido", "adelanto", "abono"]
    pago: Literal["yo", "ella"]
    total: int = Field(strict=True, ge=1, le=MAXIMO)
    categoria: str = "Otros"
    mi_parte: int | None = Field(None, strict=True, ge=0, le=MAXIMO)

    @model_validator(mode="after")
    def coherente(self):
        if self.fecha.year < 1000 or self.fecha > local().date():
            raise ValueError("Elige una fecha válida hasta hoy.")
        if self.categoria not in CATEGORIAS:
            raise ValueError("Categoría desconocida.")
        if self.tipo == "adelanto" and self.pago != "yo":
            raise ValueError("Los adelantos son pagos tuyos por tu pareja.")
        if self.tipo == "personal" and self.pago != "yo":
            raise ValueError("Elige compartido para registrar lo que pagó tu pareja.")
        if self.mi_parte is not None and (self.tipo != "compartido" or self.mi_parte > self.total):
            raise ValueError("El reparto no coincide con el importe.")
        return self

    def desglose(self):
        if self.tipo == "personal":
            return self.total, 0
        if self.tipo == "adelanto":
            # Javier cubrió el importe completo por su pareja. No es consumo propio.
            return 0, self.total
        if self.tipo == "abono":
            # Si yo le pago a ella, reduzco mi deuda. El abono no es otro gasto.
            return 0, self.total if self.pago == "yo" else -self.total
        parte = self.mi_parte
        if parte is None:
            # El centavo impar queda a cargo de quien adelantó el dinero.
            parte = (self.total + int(self.pago == "yo")) // 2
        return parte, (self.total if self.pago == "yo" else 0) - parte


@router.get("")
def consultar(mes: Annotated[str | None, Query(pattern=MES)] = None):
    hoy = local().date().isoformat()
    mes = mes or hoy[:7]
    with almacen().db() as db:
        filas = [dict(r) for r in db.execute(
            "SELECT * FROM gastos WHERE fecha BETWEEN ? AND ? ORDER BY fecha DESC, rowid DESC",
            (mes+"-01", mes+"-31"))]
        saldo = db.execute("SELECT COALESCE(SUM(saldo),0) FROM gastos").fetchone()[0]
    return {"mes":mes, "hoy":hoy, "categorias":CATEGORIAS, "movimientos":filas, "saldo":saldo,
            "mi_gasto":sum(r["parte"] for r in filas),
            "adelantado":sum(r["total"] for r in filas if r["tipo"] == "adelanto"),
            "compartido":sum(r["total"] for r in filas if r["tipo"] == "compartido")}


@router.put("/{identificador}")
def guardar(identificador: UUID, datos: Movimiento):
    parte, saldo = datos.desglose()
    valores = (datos.fecha.isoformat(), datos.concepto, datos.tipo, datos.pago, datos.total,
               datos.categoria, datos.mi_parte, parte, saldo)
    clave = str(identificador)
    with almacen().db() as db:
        if datos.version == 0:
            cambio = db.execute("""INSERT OR IGNORE INTO gastos
                (fecha,concepto,tipo,pago,total,categoria,mi_parte,parte,saldo,id,version)
                VALUES(?,?,?,?,?,?,?,?,?,?,1)""", (*valores,clave))
        else:
            cambio = db.execute("""UPDATE gastos SET fecha=?,concepto=?,tipo=?,pago=?,total=?,
                categoria=?,mi_parte=?,parte=?,saldo=?,version=version+1 WHERE id=? AND version=?""",
                (*valores,clave,datos.version))
        if not cambio.rowcount:
            raise HTTPException(409, "Este movimiento cambió. Vuelve al historial y actualiza.")
    return {"id":clave, "version":datos.version+1}


@router.delete("/{identificador}")
def eliminar(identificador: UUID, version: Annotated[int, Query(ge=1)]):
    with almacen().db() as db:
        fila = db.execute("DELETE FROM gastos WHERE id=? AND version=?", (str(identificador),version))
        if not fila.rowcount:
            raise HTTPException(409, "El movimiento cambió. Actualiza el historial.")
    return {"ok":True}


def orden(texto):
    """Un comando solo abre un borrador. La escritura requiere confirmar en el formulario."""
    frase = re.sub(r"^(?:oye[ ,]+)?jarvis[ ,]+", "", texto.strip(), flags=re.I).strip(" .¡!¿?")
    if re.fullmatch(r"(?:(?:abre|ver|muestra|muéstrame) )?(?:mis )?gastos", frase, re.I):
        return {"vista":"historial"}
    if re.fullmatch(r"(?:(?:abre|ver|muestra|muéstrame) )?(?:mis )?adelantos", frase, re.I):
        return {"vista":"historial","filtro":"adelanto"}
    # La expresión explícita «por ella» reserva el 100 % para la pareja.
    prefijo = r"(?:anota|registra|agrega|añade)(?: un)?"
    pareja = r"(?:por|para) (?:ella|mi novia|mi pareja)"
    inicio = re.match(rf"^(?:{prefijo} (?:adelanto|gasto {pareja})|pagu[ée] {pareja})(?= |$)", frase, re.I)
    adelanto = bool(inicio)
    if inicio:
        resto = re.sub(r"^(?:de |por )?", "", frase[inicio.end():].strip(), flags=re.I)
        frase = "Pagué " + resto
    if re.match(rf"^(?:pagu[ée]|{prefijo} gasto) ", frase, re.I):
        frase, veces = re.subn(rf"[, ]+{pareja}(?=[, ]|$)[, ]*", " ", frase, count=1, flags=re.I)
        adelanto = adelanto or bool(veces)
        frase = frase.strip()
    patron = (r"(?:(?:anota|registra|agrega|añade)(?: un)? (?:gasto|gastos)(?: (compartido|personal))?"
              r"(?: de)?|gast[ée]|pagu[ée]|(mi novia|ella) pag[óo])"
              r"\s*\$?\s*([0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]{1,2})?|[0-9]+(?:[.,][0-9]{1,2})?)(?:\s*(?:pesos|mxn))?(?:\s+(?:en |de |por )?(.+))?")
    m = re.fullmatch(patron, frase, re.I)
    if not m:
        if adelanto:
            return {"vista":"nuevo","tipo":"adelanto","pago":"yo"}
        if re.match(r"^(?:anota|registra|agrega|añade)(?: un)? gastos?\b", frase, re.I):
            return {"vista":"nuevo"}
        return None
    tipo, ella, importe, concepto = m.groups()
    if re.search(r",\d{3}", importe):
        importe = importe.replace(",", "")
    pesos, _, centavos = importe.replace(",", ".").partition(".")
    total = int(pesos)*100 + int(centavos.ljust(2,"0")) if len(pesos) <= 7 else 0
    if total < 1 or total > MAXIMO:
        return {"vista":"nuevo"}
    concepto = concepto or ""
    if adelanto:
        return {"vista":"nuevo","tipo":"adelanto","pago":"yo","total":total,"concepto":concepto}
    cierre = re.search(r"[, ]+(?:(con mi novia|a medias|entre los dos|compartido)|pag[óo] (mi novia|ella))$", concepto, re.I)
    if cierre:
        concepto = concepto[:cierre.start()]
        ella = ella or cierre[2]
    return {"vista":"nuevo", "tipo":"compartido" if ella or cierre or (tipo or "").lower()=="compartido" else "personal",
            "pago":"ella" if ella else "yo", "total":total, "concepto":concepto}
