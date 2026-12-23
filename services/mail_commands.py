"""Referencias a posiciones de la última lista. Nunca se infiere un envío."""
import re

from services.preference_service import normalizar

ORDINALES = ("primero", "segundo", "tercero", "cuarto", "quinto", "sexto",
             "septimo", "octavo", "noveno", "decimo")
POSICION = (r"(?:(?:al|el|la) )?(?:correo |mensaje )?(?:numero )?"
            r"(?P<posicion>primer|" + "|".join(ORDINALES) + r"|\d{1,2})"
            r"(?: correo| mensaje)?")


def orden_correo(texto):
    original = re.sub(r"^(?:oye[ ,]+)?jarvis[ ,]+", "", texto.strip(), flags=re.I)
    original = re.sub(r"[, ]+por favor[.!]?$", "", original, flags=re.I)
    t = normalizar(original)
    if t in {"mis correos", "que correos importantes tengo", "correos importantes"}:
        return {"modulo": "gmail", "accion": "importantes"}
    if t in {"mis ultimos correos", "ultimos correos", "leeme mis ultimos correos"}:
        return {"modulo": "gmail", "accion": "ultimos"}
    if t in {"mis correos de hoy", "correos de hoy", "que correos me llegaron hoy"}:
        return {"modulo": "gmail", "accion": "correos_hoy"}
    leer = re.fullmatch(r"(?:leeme|lee|puedes leerme) (?:completo )?" + POSICION +
                        r"(?: completo| entero| en voz alta)?", t)
    borrador = re.fullmatch(
        r"(?:prepara|escribe|redacta|haz)(?:me)? (?:una? |la |el )?"
        r"(?:borrador(?: de respuesta)?|respuesta) (?:para |a |del |de )?" + POSICION +
        r"(?:(?:[,.:] | )(?:diciendo(?:le)? que |para |indicando que |que )?.+)?", t)
    match = leer or borrador
    if match:
        posicion = match["posicion"]
        numero = int(posicion) if posicion.isdigit() else (
            1 if posicion == "primer" else ORDINALES.index(posicion) + 1)
        return {"modulo": "gmail", "accion": "leer" if leer else "borrador",
                "parametros": {"numero": numero, "indicacion": original if borrador else ""}}
