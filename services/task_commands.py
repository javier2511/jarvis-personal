"""Órdenes explícitas. Las respuestas del modelo no pueden crear ni eliminar pendientes."""
import re
from datetime import datetime, timedelta

from services.alert_service import almacen, local


AYUDA = "Indica el pendiente y una hora. Por ejemplo, «Recuérdame llamar a Ana mañana a las 9»."
NUMEROS = dict(zip("cero una dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciséis diecisiete dieciocho diecinueve veinte".split(), range(21)))
NUMEROS.update(un=1, treinta=30, cuarenta=40, sesenta=60)


def normalizar_hora(texto):
    def convertir(m):
        return m[1] + str(NUMEROS.get(m[2].lower(), m[2]))
    texto = re.sub(r"\ben media hora\b", "en 30 minutos", texto, flags=re.I)
    texto = re.sub(r"\b(en )([a-zé]+)(?= (?:minutos?|horas?)\b)", convertir, texto, flags=re.I)
    texto = re.sub(r"\b(a (?:las|la) )([a-zé]+)\b", convertir, texto, flags=re.I)
    return re.sub(r"\b(a (?:las|la) \d{1,2}) y (media|cuarto)\b",
                  lambda m: m[1] + (":30" if m[2].lower() == "media" else ":15"), texto, flags=re.I)


RELATIVO = re.compile(r"\ben (un|una|\d{1,4}) (minutos?|horas?)\b", re.I)
ABSOLUTO = re.compile(
    r"\b(?:(hoy|mañana|pasado mañana) )?a (?:las|la) (\d{1,2})(?::(\d{2}))?"
    r"(?: *(a\.? *m\.?|p\.? *m\.?|de la mañana|de la tarde|de la noche))?(?![\w:])", re.I)


def extraer(texto, ahora):
    texto = normalizar_hora(texto)
    candidatos = list(RELATIVO.finditer(texto)) + list(ABSOLUTO.finditer(texto))
    if len(candidatos) != 1:
        raise ValueError(AYUDA)
    m = candidatos[0]
    titulo = (texto[:m.start()] + " " + texto[m.end():]).strip(" ,.")
    ambiguo = (
        r"\b(hoy|mañana|lunes|martes|mi[eé]rcoles|jueves|viernes|s[aá]bado|domingo|cada|todos los días|"
        r"y media|y cuarto|menos cuarto|y \d+ minutos?|dentro de|pr[oó]xim[oa]|"
        r"\d{1,2} de (?:enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre))\b"
    )
    if not titulo or re.search(ambiguo, titulo, re.I):
        raise ValueError("Usa una sola fecha y hora. Para otro día, elige la fecha en Pendientes.")
    if m.re == RELATIVO:
        cantidad, unidad = m.groups()
        minutos = int(cantidad) if cantidad.isdigit() else 1
        if unidad.lower().startswith("hora"):
            minutos *= 60
        vence = ahora + timedelta(minutes=minutos)
    else:
        dia, hora, minuto, periodo = m.groups()
        h, mm = int(hora), int(minuto or 0)
        if h > 23 or mm > 59 or (periodo and not 1 <= h <= 12):
            raise ValueError(AYUDA)
        if periodo:
            h = h % 12 + (12 if periodo.lower().startswith("p") or periodo.lower().endswith(("tarde", "noche")) else 0)
        dias = {"mañana": 1, "pasado mañana": 2}.get((dia or "").lower(), 0)
        vence = ahora.replace(hour=h, minute=mm, second=0, microsecond=0) + timedelta(days=dias)
        if not dia and vence <= ahora:
            vence += timedelta(days=1)
    return titulo, vence


def orden_pendiente(texto):
    texto = re.sub(r"^(?:jarvis[ ,]+)?(?:por favor[ ,]+)?", "", " ".join(texto.split()), flags=re.I).strip("¿?¡! .")
    if re.fullmatch(r"(?:cu[aá]les son mis pendientes|qu[eé] pendientes tengo|mis pendientes|(?:dime|mu[eé]strame|lee|l[eé]eme) mis pendientes)", texto, re.I):
        tareas = [t for t in almacen().pendientes() if not t["hecha"]]
        lineas = []
        ahora = local()
        for tarea in tareas[:10]:
            fecha = datetime.fromtimestamp(tarea["vence"], ahora.tzinfo) if tarea["vence"] else None
            lineas.append(tarea["titulo"] + (f" · {fecha:%d/%m %H:%M}" if fecha else ""))
        resumen = ("No tienes pendientes." if not tareas else
                   "Tienes un pendiente." if len(tareas) == 1 else f"Tienes {len(tareas)} pendientes.")
        return {"texto": "\n".join([resumen, *lineas]),
                "texto_voz": " ".join([resumen, *[t["titulo"] + "." for t in tareas[:3]]]),
                "actualizar": "avisos"}
    intento = re.fullmatch(r"(recu[eé]rdame|av[ií]same|(?:agrega|a[ñn]ade|anota|crea) (?:un )?pendiente)[:, ]+(.+)", texto, re.I)
    if not intento:
        return None
    titulo = normalizar_hora(intento[2].strip())
    sin_hora = intento[1].lower().endswith("pendiente")
    if not sin_hora and re.match(r"^(?:que |qué |c[oó]mo |cu[aá]ndo |qui[eé]n |d[oó]nde )", titulo, re.I) and not (RELATIVO.search(titulo) or ABSOLUTO.search(titulo)):
        return None
    try:
        vence = None
        if not sin_hora or RELATIVO.search(titulo) or ABSOLUTO.search(titulo):
            titulo, vence = extraer(titulo, local())
        almacen().crear(titulo, vence)
        respuesta = (f"Te lo recordaré el {vence:%d/%m} a las {vence:%H:%M} (CDMX). " if vence else
                     "Pendiente guardado sin aviso. ") + titulo
    except ValueError as exc:
        respuesta = str(exc)
    return {"texto": respuesta, "actualizar": "avisos"}
