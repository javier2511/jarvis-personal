"""Clasificación local de encabezados. No se usan cuerpos para determinar prioridad."""
import re
from email.utils import parseaddr

from services.preference_service import normalizar

DOMINIOS_LINKEDIN = ("linkedin.com", "linkedinmail.com")
ORDEN = {"urgente": 0, "importante": 1, "informativo": 2}


def _dominio(dominio, base):
    return dominio == base or dominio.endswith("." + base)


def _coincide(objetivo, nombre, direccion):
    dominio = direccion.rpartition("@")[2]
    if objetivo == "linkedin":
        return any(_dominio(dominio, base) for base in DOMINIOS_LINKEDIN)
    if "@" in objetivo:
        return direccion == objetivo
    if "." in objetivo and " " not in objetivo:
        return _dominio(dominio, objetivo)
    return (f" {objetivo} " in f" {nombre} " or objetivo in dominio.split(".")
            or objetivo == direccion.partition("@")[0])


class Prioridades:
    def __init__(self, reglas, consulta=""):
        self.remitentes = {"linkedin": "ignorar"}
        self.remitentes.update({r["objetivo"]: r["valor"] for r in reglas if r["tipo"] == "correo"})
        self.consulta = normalizar(consulta)
        self.objetivos = sorted(self.remitentes, key=lambda o: ("@" in o, "." in o, len(o)), reverse=True)

    def _explicito(self, objetivo):
        if objetivo == "linkedin":
            return bool(re.search(r"\blinkedin(?:mail)?\b", self.consulta))
        return bool(re.search(r"(?<![\w.])" + re.escape(objetivo) + r"(?![\w.])", self.consulta))

    def excluir_linkedin(self):
        return self.remitentes["linkedin"] == "ignorar" and not self._explicito("linkedin")

    def clasificar(self, mensaje):
        nombre, direccion = parseaddr(mensaje.get("remitente", ""))
        direccion = normalizar(direccion)
        nombre = normalizar(nombre)
        # Direcciones exactas prevalecen sobre dominios y nombres.
        objetivo = next((o for o in self.objetivos if _coincide(o, nombre, direccion)), "")
        regla = self.remitentes.get(objetivo)
        mensaje["priorizado"] = regla == "priorizar"
        if regla == "ignorar" and not self._explicito(objetivo):
            return None
        asunto = normalizar(mensaje.get("asunto") or "")
        etiquetas = set(mensaje.get("labels") or [])
        if re.search(r"\b(urgente|vence hoy|vence en \d+ horas?|accion inmediata|plazo final|respuesta hoy|urgent|due today)\b", asunto):
            return "urgente"
        if regla == "priorizar" or "IMPORTANT" in etiquetas:
            return "importante"
        if (etiquetas & {"CATEGORY_UPDATES", "CATEGORY_FORUMS", "CATEGORY_SOCIAL", "CATEGORY_PROMOTIONS"}
                or re.search(r"^(no[._-]?reply|do[._-]?not[._-]?reply|newsletter|notifications?)\b", direccion)
                or re.search(r"\b(boletin|newsletter|resumen semanal)\b", asunto)):
            return "informativo"
        return "importante"
