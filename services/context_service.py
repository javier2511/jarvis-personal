"""Plan del día. Intervalos locales, reglas explicables y ninguna acción externa."""
import re
from dataclasses import dataclass
from datetime import datetime, timedelta

from services.alert_service import CDMX
from services.preference_service import normalizar


def intencion(texto):
    frase = re.sub(r"^(?:oye[ ,]+)?jarvis[ ,]+", "", normalizar(texto)).strip("¿?¡! .")
    frase = re.sub(r"[, ]+por favor$", "", frase)
    if frase in {"que hago ahora", "que hago ahorita", "que hago hoy", "que sigue", "que sigue hoy", "que hago primero", "que tengo ahora",
                 "que debo priorizar", "que debo priorizar hoy", "que deberia priorizar", "que deberia priorizar hoy", "que priorizo hoy",
                 "que deberia hacer ahora", "por donde empiezo", "mis prioridades", "mis prioridades de hoy",
                 "dame mis prioridades", "que me recomiendas hacer", "como va mi dia",
                 "mi dia", "organiza mi dia", "dame mi plan del dia", "dame un resumen de mi dia"}:
        return "prioridad"
    if frase in {"cuando tengo tiempo libre", "cuando tengo un hueco", "cuando tengo un espacio libre",
                 "cual es mi siguiente espacio libre", "cuando estoy libre", "cuando puedo concentrarme"}:
        return "hueco"
    if frase in {"tengo conflictos", "tengo conflictos hoy", "se me empalma algo", "tengo empalmes",
                 "tengo empalmes hoy", "que se me empalma", "hay conflictos en mi agenda"}:
        return "cruces"


def corto(texto):
    limpio = " ".join(str(texto).split())
    return limpio if len(limpio) <= 85 else limpio[:82] + "…"


@dataclass(frozen=True, order=True)
class Bloque:
    inicio: datetime
    fin: datetime
    titulo: str
    tipo: str = "agenda"

    def contiene(self, hora):
        return self.inicio <= hora < self.fin


def eventos_hoy(agenda, ahora):
    if not agenda or agenda.get("fecha") != ahora.date().isoformat():
        return [], False
    bloques = []
    completo = len(agenda["eventos"]) < 20
    for evento in agenda["eventos"]:
        if not evento.get("inicio") and not evento.get("fin"):
            continue  # Una fecha sin hora no acredita que todo el día esté ocupado.
        try:
            inicio, fin = (datetime.fromisoformat(evento[k]) for k in ("inicio", "fin"))
            if not inicio.tzinfo or not fin.tzinfo or inicio >= fin:
                raise ValueError
            if fin > ahora:
                bloques.append(Bloque(inicio.astimezone(CDMX), fin.astimezone(CDMX), corto(evento["titulo"])))
        except (ValueError, KeyError, TypeError):
            completo = False
    return sorted(bloques), completo


def ventana(ahora, bloques, minutos):
    """Primer intervalo continuo antes de terminar el día. Fusiona solapamientos."""
    inicio = ahora.replace(second=0, microsecond=0)
    if inicio < ahora:
        inicio += timedelta(minutes=1)
    limite = ahora.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
    duracion = timedelta(minutes=minutos)
    for bloque in sorted(bloques):
        if inicio + duracion <= min(limite, bloque.inicio):
            return inicio, inicio + duracion
        inicio = max(inicio, bloque.fin)
    if inicio + duracion <= limite:
        return inicio, inicio + duracion
    return None


def vencimiento(tarea):
    return datetime.fromtimestamp(tarea["vence"], CDMX) if tarea["vence"] is not None else None


def coincidencias(tareas, bloques, ahora):
    for tarea in tareas:
        hora = vencimiento(tarea)
        if tarea["hecha"] or not hora or hora <= ahora:
            continue
        for bloque in bloques:
            if bloque.contiene(hora):
                yield tarea, hora, bloque
                break


def cambios_agenda(servicio, calendario, ahora):
    """Sólo con permiso y tareas próximas. Almacena un aviso por tarea, sin datos del evento en push."""
    with servicio.db() as db:
        if not servicio.ajustes(db).cruces:
            return
    tareas = [t for t in servicio.pendientes() if not t["hecha"] and t["vence"]
              and ahora < vencimiento(t) <= ahora+timedelta(hours=2)]
    if not tareas:
        return
    bloques, _ = eventos_hoy(calendario.agenda(), ahora)
    avisos = {}
    for tarea, hora, bloque in coincidencias(tareas, bloques, ahora):
        if bloque.inicio <= ahora+timedelta(minutes=30):
            avisos[tarea["id"]] = (hora, bloque)
    with servicio.db() as db:
        if not servicio.ajustes(db).cruces:
            return
        for tarea in tareas:
            clave = "cruce-" + tarea["id"]
            if tarea["id"] not in avisos:
                db.execute("DELETE FROM avisos WHERE clave=?", (clave,))
                continue
            if not db.execute("SELECT 1 FROM tareas WHERE id=? AND vence=? AND hecha=0",
                              (tarea["id"], tarea["vence"])).fetchone():
                continue
            hora, bloque = avisos[tarea["id"]]
            texto = (f'«{corto(tarea["titulo"])}» vence a las {hora:%H:%M}, durante '
                     f'«{bloque.titulo}» ({bloque.inicio:%H:%M}–{bloque.fin:%H:%M}).')
            servicio.emitir(db, clave, "cruces", "Revisa este pendiente", texto, ahora, hora)
            db.execute("UPDATE avisos SET texto=? WHERE clave=?", (texto, clave))


def calcular(ahora, lecturas, tareas, ruta, trafico_activo):
    agenda = lecturas.get("agenda")
    correo = lecturas.get("correo")
    recuperacion = lecturas.get("salud")
    eventos, completa = eventos_hoy(agenda, ahora)
    bloques = eventos.copy()
    faltantes = []
    if not completa:
        faltantes.append("Agenda incompleta" if agenda else "Agenda sin actualizar")
    if correo is None:
        faltantes.append("Gmail sin actualizar")
    if recuperacion is None:
        faltantes.append("Sin recuperación de hoy")
    if ruta:
        bloques.append(ruta)
        bloques.sort()
    elif trafico_activo:
        faltantes.append("Sin estimación de salida vigente")
    else:
        faltantes.append("Tráfico desactivado")

    tareas = sorted((t for t in tareas if not t["hecha"]), key=lambda t: t["vence"] or float("inf"))
    urgentes = (correo or {}).get("urgentes", 0)
    importantes = (correo or {}).get("importantes", 0)
    bajo = recuperacion is not None and recuperacion <= 33
    proximo = next((b for b in bloques if b.inicio > ahora), None)
    actual = next((b for b in bloques if b.contiene(ahora)), None)
    tarea = tareas[0] if tareas else None
    vence = vencimiento(tarea) if tarea else None
    titulo = corto(tarea["titulo"]) if tarea else ""
    cruces = []
    for i, b in enumerate(bloques):
        for otro in bloques[i+1:]:
            if otro.inicio >= b.fin:
                break
            cruces.append((max(ahora, otro.inicio), "agenda",
                           f'«{b.titulo}» y «{otro.titulo}» coinciden de {otro.inicio:%H:%M} a {min(b.fin, otro.fin):%H:%M}.'))
    sugerencias = {}
    for t, hora, b in coincidencias(tareas, bloques, ahora):
        cruces.append((max(ahora, b.inicio), "pendientes",
                       f'«{corto(t["titulo"])}» vence a las {hora:%H:%M}, durante «{b.titulo}» ({b.inicio:%H:%M}–{b.fin:%H:%M}).'))
        propuesta = b.inicio - timedelta(minutes=10)
        if completa and propuesta > ahora and not any(x.contiene(propuesta) for x in bloques):
            sugerencias[cruces[-1]] = {"id": t["id"], "vence": t["vence"], "nueva": int(propuesta.timestamp()),
                                      "hora": propuesta.strftime("%H:%M"), "titulo": corto(t["titulo"])}
    cruces.sort()

    def ficha(tipo, titulo, motivo):
        return {"tipo": tipo, "titulo": titulo, "motivo": motivo}

    # Priorizar seguridad y compromisos inminentes antes de sugerir trabajo de concentración.
    if ruta and ruta.inicio <= ahora+timedelta(minutes=10):
        salida = f"Salida prevista a las {ruta.inicio:%H:%M}" if ruta.inicio > ahora else "Es hora de salir al trabajo"
        aviso = ficha("trafico", salida, f"Si aún no sales, revisa el trayecto. Tu hora objetivo es {ruta.fin:%H:%M}.")
    elif cruces and cruces[0][0] <= ahora+timedelta(minutes=30):
        aviso = ficha(cruces[0][1], "Revisa un cruce de horarios", cruces[0][2])
    elif actual:
        aviso = ficha(actual.tipo, actual.titulo, f"En curso hasta las {actual.fin:%H:%M}.")
    elif proximo and proximo.inicio <= ahora+timedelta(minutes=15) and (not vence or vence >= proximo.inicio):
        aviso = ficha(proximo.tipo, f"Prepárate para {proximo.titulo}", f"Empieza a las {proximo.inicio:%H:%M}.")
    elif vence and vence <= ahora+timedelta(minutes=30):
        plazo = f"Venció el {vence:%d/%m} a las {vence:%H:%M}." if vence <= ahora else f"Vence a las {vence:%H:%M}."
        aviso = ficha("pendientes", titulo, plazo)
    elif urgentes:
        motivo = "Hay un correo marcado como urgente." if urgentes == 1 else f"Hay {urgentes} correos marcados como urgentes."
        aviso = ficha("correo", "Revisa el correo urgente", motivo)
    elif bajo:
        aviso = ficha("salud", "Empieza con una pausa", f"WHOOP indica {recuperacion:g} % de recuperación. Prueba un bloque corto después.")
    elif tarea and (not vence or vence.date() == ahora.date()):
        aviso = ficha("pendientes", titulo, f"Vence a las {vence:%H:%M}." if vence else "Pendiente sin hora asignada.")
    elif importantes:
        aviso = ficha("correo", "Revisa tus correos importantes", f"Hay {importantes} por revisar entre los recientes.")
    elif proximo:
        aviso = ficha(proximo.tipo, proximo.titulo, f"Tu siguiente compromiso empieza a las {proximo.inicio:%H:%M}.")
    elif not completa:
        aviso = ficha("agenda", "Revisa tu agenda", "No tengo suficientes datos para confirmar tus compromisos.")
    else:
        aviso = ficha("agenda", "Sin compromisos próximos", "No veo más eventos con hora para hoy en tu calendario principal.")

    if cruces and aviso["motivo"] == cruces[0][2] and cruces[0] in sugerencias:
        aviso["adelantar"] = sugerencias[cruces[0]]

    minutos = 15 if bajo else 25
    hueco = ventana(ahora, bloques, minutos) if completa else None
    if hueco:
        inicio, fin = hueco
        uso = "Haz una pausa breve y retoma una tarea ligera." if bajo else "Puedes reservar este bloque para concentrarte."
        if not bajo and (urgentes or importantes):
            uso = "Puedes usar este bloque para revisar los correos prioritarios."
        elif not bajo and tarea and (not vence or inicio < vence <= ahora.replace(hour=23, minute=59, second=59)):
            uso = f'Puedes avanzar en «{titulo}».'
        espacio = ficha("agenda", f"{inicio:%H:%M} – {fin:%H:%M}", f"{minutos} min sin eventos con hora ni traslados previstos. {uso}")
    else:
        espacio = ficha("agenda", "Sin bloque confirmado",
                        "Actualiza la agenda para comprobar tu disponibilidad." if not completa else
                        f"No veo un bloque de {minutos} minutos antes de medianoche.")

    detalle = []
    if proximo:
        detalle.append(ficha(proximo.tipo, proximo.titulo, f"De {proximo.inicio:%H:%M} a {proximo.fin:%H:%M}."))
    if tarea:
        detalle.append(ficha("pendientes", titulo, f"Vence el {vence:%d/%m} a las {vence:%H:%M}." if vence else "Sin hora asignada."))
    if correo is not None:
        detalle.append(ficha("correo", "Correo reciente", f'Urgentes · {urgentes}    Importantes · {importantes}    Revisados · {correo["revisados"]}'))
    if recuperacion is not None:
        detalle.append(ficha("salud", f"Recuperación del {recuperacion:g} %", "Prefiere bloques cortos y descansos." if bajo else "Ajusta el ritmo a cómo te sientas."))
    if ruta and ruta != proximo:
        detalle.append(ficha("trafico", "Trayecto al trabajo", f"Salida estimada a las {ruta.inicio:%H:%M}. Objetivo de llegada a las {ruta.fin:%H:%M}."))
    return {"hora": ahora.strftime("%H:%M"), "prioridad": aviso, "hueco": espacio,
            "cruces": [ficha(tipo, f"Cruce {i+1}", texto) for i, (_, tipo, texto) in enumerate(cruces[:5])],
            "total_cruces": len(cruces), "agenda_completa": completa, "faltantes": faltantes,
            "detalle": [d for d in detalle if d["titulo"] != aviso["titulo"] or d["tipo"] != aviso["tipo"]]}


def responder(plan, tema):
    if tema == "cruces":
        if plan["cruces"]:
            texto = plan["cruces"][0]["motivo"]
        else:
            texto = ("No veo cruces en los horarios que tengo para hoy." if plan["agenda_completa"] else
                     "Necesito la agenda actualizada para comprobar los cruces.")
    else:
        item = plan[tema]
        texto = item["titulo"] + ". " + item["motivo"]
        if tema == "prioridad" and item["tipo"] not in {"trafico", "agenda"} and plan["agenda_completa"]:
            tramo = plan["hueco"]["titulo"]
            if " – " in tramo:
                texto += " Tu próximo bloque sin eventos es de " + tramo.replace(" – ", " a ") + "."
    if tema == "hueco":
        if " – " in plan["hueco"]["titulo"]:
            texto = "De " + texto.replace(" – ", " a ", 1)
    return {"texto": texto, "texto_voz": texto, "panel": {"tipo": "contexto", "datos": plan, "tema": tema}}
