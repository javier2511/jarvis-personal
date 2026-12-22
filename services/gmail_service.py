from __future__ import annotations

import base64
import os
import re
from datetime import datetime, timedelta
from email.header import decode_header, make_header
from email.utils import parseaddr
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Dict, List
from zoneinfo import ZoneInfo

from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

from services.calendar_service import SCOPES


MEXICO_TZ = ZoneInfo("America/Mexico_City")
DOMINIOS_LINKEDIN = ("linkedin.com", "linkedinmail.com")


class _TextoHTML(HTMLParser):
    """Convierte correos HTML en texto sin cargar imágenes ni ejecutar contenido."""

    def __init__(self):
        super().__init__()
        self.partes = []
        self.omitir = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"head", "style", "script", "template"}:
            self.omitir += 1
        elif not self.omitir and tag in {"br", "p", "li", "div", "tr", "h1", "h2"}:
            self.partes.append("\n")

    def handle_endtag(self, tag):
        if tag in {"head", "style", "script", "template"}:
            self.omitir = max(0, self.omitir - 1)

    def handle_data(self, data):
        if not self.omitir:
            self.partes.append(data)

    def texto(self):
        lineas = "".join(self.partes).splitlines()
        return "\n".join(linea.strip() for linea in lineas if linea.strip())


class GmailService:
    """
    Lectura de Gmail para Jarvis.

    Reutiliza el mismo token OAuth de Google Calendar.
    Por ahora usa gmail.readonly: no envía, elimina ni modifica correos.
    """

    def __init__(self):
        self.token_path = Path(
            os.getenv(
                "GOOGLE_TOKEN_PATH",
                "token.json",
            )
        )

    def cargar_credenciales(self):
        if not self.token_path.exists():
            return None

        try:
            credentials = Credentials.from_authorized_user_file(
                str(self.token_path),
                SCOPES,
            )
        except Exception:
            return None

        if credentials.expired and credentials.refresh_token:
            credentials.refresh(GoogleRequest())

            self.token_path.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

            self.token_path.write_text(
                credentials.to_json(),
                encoding="utf-8",
            )

        if not credentials.valid:
            return None

        if not credentials.has_scopes(
            ["https://www.googleapis.com/auth/gmail.readonly"]
        ):
            return None

        return credentials

    def esta_conectado(self) -> bool:
        try:
            return self.cargar_credenciales() is not None
        except Exception:
            return False

    def obtener_servicio(self):
        credentials = self.cargar_credenciales()

        if not credentials:
            raise RuntimeError(
                "Gmail todavía no está autorizado. "
                "Abre /google/login una vez para conceder acceso de lectura."
            )

        return build(
            "gmail",
            "v1",
            credentials=credentials,
            cache_discovery=False,
        )

    @staticmethod
    def _decode_header(valor: str | None) -> str:
        if not valor:
            return ""

        try:
            return str(make_header(decode_header(valor)))
        except Exception:
            return valor

    @staticmethod
    def _headers_a_dict(payload: Dict[str, Any]) -> Dict[str, str]:
        headers = payload.get("headers", []) or []

        return {
            str(item.get("name", "")).lower():
                str(item.get("value", ""))
            for item in headers
            if item.get("name")
        }

    @classmethod
    def _extraer_texto_payload(cls, payload: Dict[str, Any]) -> str:
        # Preferir texto plano incluso cuando la parte HTML viene primero.
        for tipo in ("text/plain", "text/html"):
            texto = cls._leer_parte(payload, tipo)
            if texto:
                return texto
        return ""

    @classmethod
    def _leer_parte(cls, parte: Dict[str, Any], tipo: str) -> str:
        if parte.get("filename"):
            return ""
        data = (parte.get("body") or {}).get("data")
        if parte.get("mimeType") == tipo and data:
            try:
                contenido = base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))
            except ValueError:
                return ""
            texto = contenido.decode("utf-8", errors="replace").strip()
            if tipo == "text/html":
                parser = _TextoHTML()
                parser.feed(texto)
                parser.close()
                return parser.texto()
            return texto

        for hija in parte.get("parts") or []:
            texto = cls._leer_parte(hija, tipo)
            if texto:
                return texto
        return ""

    def _obtener_mensaje(self, message_id: str) -> Dict[str, Any]:
        service = self.obtener_servicio()

        mensaje = (
            service.users()
            .messages()
            .get(
                userId="me",
                id=message_id,
                format="full",
            )
            .execute()
        )

        payload = mensaje.get("payload", {}) or {}
        headers = self._headers_a_dict(payload)

        timestamp_ms = mensaje.get("internalDate")
        fecha_local = None

        if timestamp_ms:
            try:
                fecha_local = datetime.fromtimestamp(
                    int(timestamp_ms) / 1000,
                    tz=MEXICO_TZ,
                )
            except Exception:
                fecha_local = None

        cuerpo = self._extraer_texto_payload(payload)

        return {
            "id": mensaje.get("id"),
            "thread_id": mensaje.get("threadId"),
            "remitente": self._decode_header(
                headers.get("from")
            ),
            "asunto": self._decode_header(
                headers.get("subject")
            ) or "(Sin asunto)",
            "fecha": (
                fecha_local.isoformat()
                if fecha_local
                else headers.get("date", "")
            ),
            "snippet": (
                mensaje.get("snippet", "")
                or ""
            ).strip(),
            "cuerpo": cuerpo,
            "labels": mensaje.get(
                "labelIds",
                [],
            ),
        }

    @staticmethod
    def _es_de_linkedin(remitente: str) -> bool:
        _, direccion = parseaddr(remitente)
        dominio = direccion.rpartition("@")[2].casefold().rstrip(".")
        return any(
            dominio == base or dominio.endswith("." + base)
            for base in DOMINIOS_LINKEDIN
        )

    def _buscar(
        self,
        query: str,
        limite: int = 8,
    ) -> List[Dict[str, Any]]:
        service = self.obtener_servicio()
        limite = max(1, min(int(limite), 20))
        omitir_linkedin = not re.search(r"\blinkedin(?:mail)?\b", query, re.I)
        if omitir_linkedin:
            # Filtrar antes de aplicar el límite para dejar sitio a otros correos.
            query += "".join(f" -from:{dominio}" for dominio in DOMINIOS_LINKEDIN)

        mensajes = []
        pagina = None
        # Cubre subdominios que Gmail pueda devolver sin hacer búsquedas ilimitadas.
        for _ in range(3):
            resultado = service.users().messages().list(
                userId="me", q=query, maxResults=limite, pageToken=pagina
            ).execute()
            for item in resultado.get("messages", []):
                if not item.get("id"):
                    continue
                mensaje = self._obtener_mensaje(item["id"])
                if omitir_linkedin and self._es_de_linkedin(mensaje.get("remitente", "")):
                    continue
                mensajes.append(mensaje)
                if len(mensajes) == limite:
                    return mensajes
            pagina = resultado.get("nextPageToken")
            if not pagina:
                break
        return mensajes

    @staticmethod
    def _resumir_lista(
        mensajes: List[Dict[str, Any]],
        encabezado: str,
    ) -> dict[str, Any] | str:
        if not mensajes:
            return "No encontré correos que coincidan."

        lineas = [encabezado]
        correos = []
        for mensaje in mensajes:
            remitente = mensaje.get("remitente") or "remitente desconocido"
            asunto = (mensaje.get("asunto") or "").strip() or "(Sin asunto)"
            cuerpo = (mensaje.get("cuerpo") or "").strip()
            contenido = (mensaje.get("snippet") or "").strip() or cuerpo
            resumen = contenido if len(contenido) <= 180 else contenido[:177].rstrip() + "..."
            linea = f"De {remitente}: {asunto}"
            lineas.append(f"{linea}. {resumen}" if resumen else linea)
            correos.append({
                "asunto": asunto,
                "remitente": remitente,
                "resumen": resumen,
                "detalle": cuerpo or contenido,
            })

        # Construir la lectura desde los encabezados, sin analizar el texto visible.
        return {
            "texto": "\n".join(lineas),
            "texto_voz": "\n".join(correo["asunto"] for correo in correos),
            "correos": {"encabezado": encabezado, "mensajes": correos},
        }

    def correos_hoy(self, limite: int = 8) -> dict[str, Any] | str:
        hoy = datetime.now(MEXICO_TZ).date()
        manana = hoy + timedelta(days=1)

        query = (
            f"after:{hoy.strftime('%Y/%m/%d')} "
            f"before:{manana.strftime('%Y/%m/%d')} "
            "-category:promotions -category:social"
        )

        mensajes = self._buscar(
            query,
            limite=limite,
        )

        if not mensajes:
            return "No encontré correos relevantes de hoy."

        return self._resumir_lista(
            mensajes,
            f"Tienes {len(mensajes)} correos relevantes de hoy.",
        )

    def importantes(self, limite: int = 6) -> dict[str, Any] | str:
        query = (
            "(is:important OR is:unread) "
            "newer_than:7d "
            "-category:promotions "
            "-category:social "
            "-category:forums"
        )

        mensajes = self._buscar(
            query,
            limite=limite,
        )

        if not mensajes:
            return (
                "No encontré correos importantes "
                "o no leídos recientes."
            )

        return self._resumir_lista(
            mensajes,
            f"Encontré {len(mensajes)} correos que conviene revisar.",
        )

    def buscar(
        self,
        consulta: str,
        limite: int = 6,
    ) -> dict[str, Any] | str:
        consulta = (consulta or "").strip()

        if not consulta:
            return "Necesito saber qué correo quieres buscar."

        mensajes = self._buscar(
            consulta,
            limite=limite,
        )

        if not mensajes:
            return (
                f"No encontré correos relacionados con {consulta}."
            )

        return self._resumir_lista(
            mensajes,
            f"Encontré {len(mensajes)} correos relacionados con {consulta}.",
        )

    def de_remitente(
        self,
        remitente: str,
        limite: int = 6,
    ) -> dict[str, Any] | str:
        remitente = (remitente or "").strip()

        if not remitente:
            return "Necesito saber de quién quieres buscar correos."

        mensajes = self._buscar(
            f"from:({remitente}) newer_than:90d",
            limite=limite,
        )

        if not mensajes:
            mensajes = self._buscar(
                f'"{remitente}" newer_than:90d',
                limite=limite,
            )

        if not mensajes:
            return (
                f"No encontré correos recientes de {remitente}."
            )

        return self._resumir_lista(
            mensajes,
            f"Encontré {len(mensajes)} correos recientes de {remitente}.",
        )

    def ultimos(self, limite: int = 5) -> dict[str, Any] | str:
        mensajes = self._buscar(
            "-category:promotions -category:social",
            limite=limite,
        )

        if not mensajes:
            return "No encontré correos recientes."

        return self._resumir_lista(
            mensajes,
            f"Tus últimos {len(mensajes)} correos relevantes son:",
        )
