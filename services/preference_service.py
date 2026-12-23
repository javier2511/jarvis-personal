"""Ajustes explícitos. Sólo las opciones conocidas se traducen en instrucciones."""
import re
import unicodedata
from datetime import datetime
from zoneinfo import ZoneInfo

TONOS = {
    "sobrio": "Usa un tono sobrio y preciso, sin bromas ni adornos.",
    "equilibrado": "Habla con calma, cercanía y humor discreto cuando encaje.",
    "ingenioso": "Usa ingenio y humor seco y sutil. En temas delicados mantén la seriedad.",
}
CORREO = {
    "ignorar": "Omitir los correos de",
    "priorizar": "Dar prioridad a los correos de",
    "mostrar": "Mostrar normalmente los correos de",
}
LONGITUD = {"breve": "Respuestas breves", "normal": "Respuestas de extensión normal"}
DIAS = ("lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo")
TIPOS = {"tono": TONOS, "correo": CORREO, "extension": LONGITUD, "conduccion": LONGITUD}


def normalizar(texto):
    texto = unicodedata.normalize("NFD", texto.casefold())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return " ".join(texto.strip(" ¿?¡!.,").split())


def orden_personal(texto):
    """Atajos frecuentes, también disponibles cuando el modelo está desconectado."""
    t = re.sub(r"^(?:oye[ ,]+)?jarvis[ ,]+", "", normalizar(texto))
    t = re.sub(r"[, ]+por favor$", "", t)
    t = re.sub(r"^(?:recuerda que |de ahora en adelante[,]? |a partir de ahora[,]? )", "", t)
    if t in {"que preferencias tengo", "mis preferencias", "muestrame mis preferencias",
             "que preferencias tengo guardadas", "que preferencias recuerdas"}:
        return {"modulo": "preferencias", "accion": "listar"}
    if t in {"salir del modo conduccion", "desactiva el modo conduccion", "ya no estoy manejando"}:
        return {"modulo": "preferencias", "accion": "salir_conduccion"}
    if "?" in texto or "¿" in texto:
        return None
    tono = re.fullmatch(r"(?:(?:usa|pon|prefiero|quiero|cambia a) (?:un |el )?)?(?:modo|tono|personalidad) (sobrio|equilibrado|ingenioso)", t)
    if tono or t in {"mas humor", "menos humor", "sin humor", "sin bromas", "se mas serio"}:
        valor = tono[1] if tono else ("ingenioso" if t == "mas humor" else "sobrio")
        return ajuste("tono", valor)
    corto = re.fullmatch(
        r"(?:(cuando (?:este manejando|este conduciendo|maneje|conduzca)|en (?:el )?modo conduccion)[, ]+)?"
        r"(?:(?:prefiero|quiero|dame|usa) )?respuestas (?:mas )?(breves|cortas|normales)", t)
    if corto:
        return ajuste("conduccion" if corto[1] else "extension",
                      "normal" if corto[2] == "normales" else "breve")
    for valor, patron in (
        ("ignorar", r"(?:ignora|omite|silencia|oculta|(?:no|nunca) me (?:leas|muestres)(?: mas)?|deja de leerme)"),
        ("mostrar", r"(?:vuelve a (?:mostrarme|mostrar|leerme|leer)|deja de (?:ignorar|omitir|priorizar))"),
        ("priorizar", r"(?:prioriza|da(?:le|les)? prioridad a|marca como importantes)"),
    ):
        correo = re.fullmatch(patron + r" (?:los )?(?:correos|emails|mensajes) de (.+)", t)
        if correo:
            if re.search(r"\b(hoy|esta vez|por ahora|manana|esta semana)\b", correo[1]):
                return None
            return ajuste("correo", valor, correo[1])
    correo = re.fullmatch(r"(?:los )?correos de (.+?) (?:siempre )?son (?:prioritarios|importantes)", t)
    if correo:
        return ajuste("correo", "priorizar", correo[1])
    gusto = re.fullmatch(
        r"(?:los (lunes|martes|miercoles|jueves|viernes|sabados|domingos) )?"
        r"prefiero (?:escuchar|oir) (.{1,100})", t)
    if gusto:
        dia = {"sabados": "sabado", "domingos": "domingo"}.get(gusto[1], gusto[1])
        return ajuste("musica", gusto[2], dia or "diario")


def musica_preferida(memoria, momento=None):
    momento = momento or datetime.now(ZoneInfo("America/Mexico_City"))
    gustos = {r["objetivo"]: r["valor"] for r in memoria.reglas() if r["tipo"] == "musica"}
    return gustos.get(DIAS[momento.weekday()], gustos.get("diario"))


def ajuste(tipo, valor, objetivo=""):
    return {"modulo": "preferencias", "accion": "ajustar",
            "parametros": {"tipo": tipo, "valor": valor, "objetivo": objetivo}}


def guardar_ajuste(memoria, parametros):
    tipo, valor = parametros.get("tipo"), parametros.get("valor")
    if tipo == "musica":
        dia = parametros.get("objetivo")
        if dia not in (*DIAS, "diario") or not isinstance(valor, str) or not 1 <= len(valor) <= 100:
            raise ValueError("Dime qué música prefieres y qué día.")
        dias = {"miercoles": "miércoles", "sabado": "sábados", "domingo": "domingos"}
        cuando = "" if dia == "diario" else " los " + dias.get(dia, dia)
        return memoria.guardar_regla({"tipo": tipo, "objetivo": dia, "valor": valor},
                                     f"Prefiero escuchar {valor}{cuando}.")
    if not isinstance(tipo, str) or not isinstance(valor, str) or valor not in TIPOS.get(tipo, {}):
        raise ValueError("Necesito que me indiques qué preferencia quieres cambiar.")
    regla = {"tipo": tipo, "valor": valor}
    if tipo == "correo":
        objetivo = normalizar(str(parametros.get("objetivo") or ""))
        if objetivo in {"mi jefe", "mi jefa", "mi jefe directo", "mi jefa directa"}:
            nombres = set()
            for item in memoria.listar():
                alias = re.fullmatch(r"(?:mi |la |el )?" + objetivo[3:] +
                                     r"(?: de javier)? (?:es|se llama) (.+)", normalizar(item["contenido"]))
                if alias and not item.get("regla"):
                    nombres.add(alias[1])
            if len(nombres) != 1:
                raise ValueError("Dime el nombre o la dirección del remitente. Por ejemplo, «Prioriza los correos de Ana Pérez».")
            objetivo = nombres.pop()
        if (not re.fullmatch(r"[\w.+@'-]+(?: [\w.'-]+)*", objetivo)
                or not 2 <= len(objetivo) <= 120 or not any(c.isalnum() for c in objetivo)
                or objetivo in {"todos", "nadie", "el", "ella"}):
            raise ValueError("Indica un solo nombre, dirección o dominio de correo.")
        if objetivo in {"linkedin.com", "linkedinmail.com", "linked in"}:
            objetivo = "linkedin"
        regla["objetivo"] = objetivo
        etiqueta = objetivo if "@" in objetivo or "." in objetivo else objetivo.title()
        if objetivo == "linkedin":
            etiqueta = "LinkedIn"
        contenido = f"{CORREO[valor]} {etiqueta}."
    elif tipo == "tono":
        contenido = f"Tono {valor}."
    else:
        contenido = LONGITUD[valor] + (" al conducir." if tipo == "conduccion" else ".")
    return memoria.guardar_regla(regla, contenido)


def estilo(memoria, conduciendo=False):
    opciones = {r["tipo"]: r["valor"] for r in memoria.reglas()}
    tono = TONOS.get(opciones.get("tono"), TONOS["equilibrado"])
    extension = opciones.get("extension")
    if conduciendo:
        extension = opciones.get("conduccion", extension)
    if extension == "breve":
        tono += " Responde en una o dos frases salvo que Javier pida detalles."
    return tono


def ejecutar_preferencia(memoria, accion, parametros):
    if accion == "listar":
        items = memoria.listar(categoria="preferencias")
        lista = [r["contenido"] for r in items]
        if not any(r.get("regla", {}).get("tipo") == "tono" for r in items):
            lista.append("Tono equilibrado por defecto.")
        if not any(r.get("regla", {}).get("objetivo") == "linkedin" for r in items):
            lista.append("Omitir los correos de LinkedIn por defecto.")
        return "Tus preferencias\n" + "\n".join("• " + linea for linea in lista)
    if accion != "ajustar":
        return "Puedes revisar tus preferencias en Memoria."
    try:
        item = guardar_ajuste(memoria, parametros)
    except ValueError as exc:
        return str(exc)
    return ("Ya tenía esa preferencia. " if item["duplicado"] else "Preferencia guardada. ") + item["contenido"]
