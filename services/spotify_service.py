import asyncio
import hashlib
import os
import re

import spotipy
from spotipy.cache_handler import CacheFileHandler
from spotipy.oauth2 import SpotifyOAuth
from spotipy.exceptions import SpotifyOauthError

from services.alert_service import almacen


SCOPES = (
    "user-read-playback-state "
    "user-modify-playback-state "
    "user-read-currently-playing"
)


class DestinoSpotify(RuntimeError):
    """Mensaje apto para mostrar cuando Spotify no puede usar el iPhone."""


class SpotifyService:

    def __init__(self):
        self.busqueda = None
        self.cache_path = os.getenv(
            "SPOTIFY_CACHE_PATH",
            "/app/data/spotify_cache"
        )

        self.cache_handler = CacheFileHandler(
            cache_path=self.cache_path
        )

        self.auth_manager = SpotifyOAuth(
            client_id=os.getenv("SPOTIFY_CLIENT_ID"),
            client_secret=os.getenv("SPOTIFY_CLIENT_SECRET"),
            redirect_uri=os.getenv("SPOTIFY_REDIRECT_URI"),
            scope=SCOPES,
            cache_handler=self.cache_handler,
            show_dialog=True,
            open_browser=False
        )

    def obtener_url_autorizacion(self, state=None):
        return self.auth_manager.get_authorize_url(state=state)

    def procesar_callback(self, codigo):
        token_info = self.auth_manager.get_access_token(
            code=codigo,
            check_cache=False
        )

        if not token_info:
            raise RuntimeError(
                "Spotify no devolvió un token."
            )

        # Guardado explícito en el volumen de Railway
        self.cache_handler.save_token_to_cache(
            token_info
        )

        return token_info

    def cliente(self):
        token_info = self.cache_handler.get_cached_token()

        if not token_info:
            raise RuntimeError(
                "Spotify no está conectado. "
                "Abre /spotify/login para autorizarlo."
            )

        if self.auth_manager.is_token_expired(token_info):
            refresh_token = token_info.get("refresh_token")

            if not refresh_token:
                raise RuntimeError(
                    "El token de Spotify expiró y no tiene refresh token. "
                    "Vuelve a conectar Spotify."
                )

            token_info = self.auth_manager.refresh_access_token(
                refresh_token
            )

            self.cache_handler.save_token_to_cache(
                token_info
            )

        return spotipy.Spotify(
            auth=token_info["access_token"]
        )

    def esta_conectado(self):
        token_info = self.cache_handler.get_cached_token()

        return bool(
            token_info
            and token_info.get("access_token")
        )

    def dispositivos(self):
        spotify = self.cliente()
        return spotify.devices().get("devices", [])

    def _playback_actual(self):
        spotify = self.cliente()
        return spotify.current_playback()

    @staticmethod
    def _clave(dispositivo):
        # Nunca enviar el ID de Spotify al chat ni al navegador.
        return hashlib.sha256(dispositivo["id"].encode()).hexdigest()

    @staticmethod
    def _guardado(db):
        fila = db.execute("SELECT valor FROM config WHERE nombre='spotify_iphone'").fetchone()
        return fila[0] if fila else None

    @staticmethod
    def _es_iphone(d):
        return bool(re.search(r"\biphone(?:\s*\d+)?\b", d.get("name") or "", re.I))

    @classmethod
    def _es_telefono(cls, d):
        tipo = (d.get("type") or "").strip().casefold()
        return tipo in {"smartphone", "iphone", "phone", "mobile"} or (
            tipo in {"", "unknown"} and cls._es_iphone(d)
            and not re.search(r"\b(alexa|echo|speaker|bocina)\b", d.get("name") or "", re.I)
        )

    @staticmethod
    def _error_consulta(exc):
        status = getattr(exc, "http_status", None)
        if status == 429:
            return "Spotify ha limitado las consultas. Espera un momento y vuelve a intentarlo."
        if status in (401, 403) or isinstance(exc, (SpotifyOauthError, RuntimeError)):
            return "Revisa la cuenta y los permisos. Vuelve a conectar Spotify desde Memoria."
        return "No pude consultar Spotify. Revisa la conexión y vuelve a intentarlo."

    def _detectar(self):
        # Connect y la reproducción actual pueden tardar en coincidir tras cambiar de salida.
        try:
            disponibles = self.dispositivos() or []
        except Exception as exc:
            raise DestinoSpotify(self._error_consulta(exc)) from exc
        try:
            actual = (self._playback_actual() or {}).get("device") or {}
        except Exception as exc:
            if not any(self._es_telefono(d) for d in disponibles):
                raise DestinoSpotify(self._error_consulta(exc)) from exc
            actual = {}

        dispositivos = list(disponibles)
        if actual.get("id"):
            dispositivos = [{**d, "is_active": False} for d in disponibles if d.get("id") != actual["id"]]
            coincidencias = [d for d in disponibles if d.get("id") == actual["id"]]
            # Una restricción o una clasificación como altavoz tiene prioridad.
            if not coincidencias or all(self._es_telefono(d) and not d.get("is_restricted") for d in coincidencias):
                dispositivos.append({**(coincidencias[0] if coincidencias else {}), **actual,
                                     "is_active": actual.get("is_active", True)})
            else:
                dispositivos.extend(coincidencias)
        elif actual:
            dispositivos.append(actual)
        moviles = [d for d in dispositivos if self._es_telefono(d)]
        validos = [d for d in moviles if isinstance(d.get("id"), str) and d["id"].strip()
                   and not d.get("is_restricted")]
        if validos:
            estado = "disponible"
        elif any(d.get("is_restricted") for d in moviles):
            estado = "restringido"
        elif moviles:
            estado = "sin_identificador"
        elif dispositivos:
            estado = "otros"
        else:
            estado = "vacio"
        return validos, estado

    @staticmethod
    def _aviso(estado):
        return {
            "restringido": "Spotify detecta el iPhone, pero impide controlarlo. Revisa los permisos y tu plan Premium.",
            "sin_identificador": "Spotify detecta el teléfono sin identificador. Reinicia Spotify y reproduce algo en Este iPhone.",
            "otros": "Spotify solo muestra otros dispositivos. En Spotify elige Este iPhone y pon una canción.",
            "vacio": "Spotify no muestra dispositivos. Pon una canción en Este iPhone y comprueba que usas la misma cuenta.",
            "disponible": "El iPhone vinculado no aparece. Abre Spotify y vuelve a elegirlo en Memoria si cambió su identificador.",
        }[estado]

    @staticmethod
    def _guardar(db, clave):
        db.execute("INSERT OR REPLACE INTO config(nombre,valor) VALUES('spotify_iphone',?)", (clave,))

    def configurar_iphone(self, seleccion=None, *, detectar_activo=False):
        """Solo consulta y vincula. Nunca inicia una canción al configurar."""
        telefonos, estado = self._detectar()
        with almacen().db() as db:
            if seleccion is not None:
                if not any(self._clave(d) == seleccion for d in telefonos):
                    raise DestinoSpotify("Ese teléfono ya no está disponible. Abre Spotify y actualiza la lista.")
                self._guardar(db, seleccion)
            guardado = self._guardado(db)
            if detectar_activo and not guardado:
                activos = [d for d in telefonos if self._es_iphone(d) and d.get("is_active")]
                if len(activos) == 1:
                    guardado = self._clave(activos[0])
                    self._guardar(db, guardado)
        return {
            "estado": estado,
            "aviso": self._aviso(estado) if not telefonos or (
                guardado and not any(self._clave(d) == guardado for d in telefonos)
            ) else "",
            "buscando": self.buscando(),
            "vinculado": bool(guardado),
            "telefonos": [
                {"clave": self._clave(d), "nombre": d.get("name") or "Teléfono",
                 "elegido": self._clave(d) == guardado, "activo": bool(d.get("is_active")),
                 "iphone": self._es_iphone(d)}
                for d in telefonos
            ],
        }

    def buscando(self):
        return self.busqueda is not None and not self.busqueda.done()

    def buscar_en_segundo_plano(self):
        if not self.buscando():
            self.busqueda = asyncio.create_task(self._buscar_activo())

    async def _buscar_activo(self):
        # El iPhone suspende Safari al cambiar de aplicación. Solo consulta durante 90 s.
        try:
            async with asyncio.timeout(90):
                while True:
                    datos = await asyncio.to_thread(self.configurar_iphone, detectar_activo=True)
                    if datos["vinculado"]:
                        break
                    await asyncio.sleep(7)
        except (TimeoutError, DestinoSpotify):
            return

    def _asegurar_dispositivo(self, preferencia=None):
        # Un destino de la IA o de una rutina nunca puede cambiar la vinculación.
        if preferencia and preferencia.casefold() not in {
            "iphone", "mi iphone", "celular", "mi celular", "teléfono", "telefono", "móvil", "movil"
        } and not self._es_iphone({"name": preferencia}):
            raise DestinoSpotify("Jarvis solo controla Spotify en tu iPhone.")
        telefonos, estado = self._detectar()
        with almacen().db() as db:
            guardado = self._guardado(db)
            if guardado:
                for d in telefonos:
                    if self._clave(d) == guardado:
                        return d
            elif telefonos:
                candidatos = [d for d in telefonos if self._es_iphone(d)]
                if len(candidatos) != 1:
                    raise DestinoSpotify("Elige tu iPhone en Memoria, en la sección Spotify.")
                destino = candidatos[0]
                self._guardar(db, self._clave(destino))
                return destino
        raise DestinoSpotify(self._aviso(estado))

    def _control_activo(self, actual):
        destino = self._asegurar_dispositivo()
        if ((actual or {}).get("device") or {}).get("id") != destino["id"]:
            raise DestinoSpotify("Spotify no está activo en tu iPhone. Pídeme que reanude la música en él.")
        return destino

    def reproducir(self, dispositivo=None):
        destino = self._asegurar_dispositivo(dispositivo)
        spotify = self.cliente()

        spotify.start_playback(
            device_id=destino["id"]
        )

        return "Reanudando Spotify en tu iPhone."

    def _buscar_playlist_usuario(self, spotify, busqueda):
        """
        Busca primero entre playlists accesibles por el usuario.

        Esto mejora frases como:
        'pon mi playlist de gym'.
        """
        texto = (busqueda or "").strip().lower()

        for prefijo in (
            "mi playlist de ",
            "mi playlist ",
            "playlist de ",
            "playlist ",
        ):
            if texto.startswith(prefijo):
                texto = texto[len(prefijo):].strip()
                break

        if not texto:
            return None

        try:
            pagina = spotify.current_user_playlists(limit=50)

            while pagina:
                for playlist in pagina.get("items", []):
                    if not playlist:
                        continue

                    nombre = (playlist.get("name") or "").strip().lower()

                    if texto == nombre or texto in nombre or nombre in texto:
                        return playlist

                if pagina.get("next"):
                    pagina = spotify.next(pagina)
                else:
                    break

        except Exception:
            # La búsqueda general seguirá funcionando aunque este intento falle.
            return None

        return None

    def reproducir_busqueda(self, busqueda, dispositivo=None):
        dispositivo = self._asegurar_dispositivo(dispositivo)
        spotify = self.cliente()
        busqueda = (busqueda or "").strip()

        if not busqueda:
            return "Necesito saber qué quieres reproducir."

        # 1) Si el usuario habla de "mi playlist", priorizamos sus playlists.
        if "playlist" in busqueda.lower():
            playlist_usuario = self._buscar_playlist_usuario(
                spotify,
                busqueda,
            )

            if playlist_usuario:
                spotify.start_playback(
                    device_id=dispositivo["id"],
                    context_uri=playlist_usuario["uri"],
                )

                return (
                    f"Reproduciendo tu playlist "
                    f"{playlist_usuario['name']}."
                )

        # 2) Hacemos búsquedas separadas. Spotify no garantiza que el primer
        # resultado combinado represente la intención del usuario.
        canciones = spotify.search(
            q=busqueda,
            type="track",
            limit=5,
        ).get("tracks", {}).get("items", [])

        artistas = spotify.search(
            q=busqueda,
            type="artist",
            limit=5,
        ).get("artists", {}).get("items", [])

        playlists = spotify.search(
            q=busqueda,
            type="playlist",
            limit=5,
        ).get("playlists", {}).get("items", [])

        consulta = busqueda.lower()

        # Si parece una petición de playlist, género, mood o música general,
        # preferimos contexto continuo antes que una canción aislada.
        pistas_contexto = (
            "playlist",
            "música",
            "musica",
            "para ",
            "tranquila",
            "relajante",
            "gym",
            "entrenar",
            "correr",
            "concentrarme",
            "trabajar",
            "fiesta",
        )

        if any(pista in consulta for pista in pistas_contexto):
            if playlists:
                playlist = playlists[0]

                spotify.start_playback(
                    device_id=dispositivo["id"],
                    context_uri=playlist["uri"],
                )

                return (
                    f"Reproduciendo la playlist "
                    f"{playlist['name']}."
                )

        # Si la consulta coincide claramente con un artista, reproducimos
        # su contexto en lugar de una sola canción encontrada por casualidad.
        if artistas:
            artista = artistas[0]
            nombre_artista = (artista.get("name") or "").lower()

            if (
                consulta == nombre_artista
                or nombre_artista in consulta
            ):
                spotify.start_playback(
                    device_id=dispositivo["id"],
                    context_uri=artista["uri"],
                )

                return (
                    f"Reproduciendo música de "
                    f"{artista['name']}."
                )

        # Para títulos o búsquedas concretas, priorizamos track.
        if canciones:
            cancion = canciones[0]

            spotify.start_playback(
                device_id=dispositivo["id"],
                uris=[cancion["uri"]],
            )

            artistas_cancion = ", ".join(
                artista["name"]
                for artista in cancion.get("artists", [])
            )

            return (
                f"Reproduciendo {cancion['name']} "
                f"de {artistas_cancion}."
            )

        if artistas:
            artista = artistas[0]

            spotify.start_playback(
                device_id=dispositivo["id"],
                context_uri=artista["uri"],
            )

            return (
                f"Reproduciendo música de "
                f"{artista['name']}."
            )

        if playlists:
            playlist = playlists[0]

            spotify.start_playback(
                device_id=dispositivo["id"],
                context_uri=playlist["uri"],
            )

            return (
                f"Reproduciendo la playlist "
                f"{playlist['name']}."
            )

        return f"No encontré resultados para {busqueda}."

    def pausar(self):
        spotify = self.cliente()
        actual = spotify.current_playback()

        if not actual:
            return "Spotify no tiene una reproducción activa."

        if not actual.get("is_playing"):
            return "Spotify ya está pausado."

        dispositivo = self._control_activo(actual)

        spotify.pause_playback(
            device_id=dispositivo["id"]
        )

        return "Spotify pausado."

    def siguiente(self):
        spotify = self.cliente()
        dispositivo = self._control_activo(spotify.current_playback())

        spotify.next_track(
            device_id=dispositivo["id"]
        )

        return "Siguiente canción."

    def anterior(self):
        spotify = self.cliente()
        dispositivo = self._control_activo(spotify.current_playback())

        spotify.previous_track(
            device_id=dispositivo["id"]
        )

        return "Canción anterior."

    def reproduccion(self):
        actual = self._playback_actual() or {}
        item = actual.get("item") or {}
        if not item or actual.get("currently_playing_type") == "ad":
            return {}
        dispositivo = actual.get("device") or {}
        with almacen().db() as db:
            guardado = self._guardado(db)
        en_iphone = bool(guardado and dispositivo.get("id") and self._clave(dispositivo) == guardado)
        return {
            "en_iphone": en_iphone,
            "cancion": item.get("name") or "Sin título",
            "artista": ", ".join(a["name"] for a in item.get("artists", []) if a.get("name")),
            "sonando": bool(actual.get("is_playing")),
            "duracion": item.get("duration_ms"),
            "posicion": actual.get("progress_ms"),
        }

    @staticmethod
    def texto_reproduccion(datos):
        if not datos:
            return "No hay una canción reproduciéndose."
        estado = "Está sonando" if datos["sonando"] else "Tienes pausada"
        artista = f', de {datos["artista"]}' if datos["artista"] else ""
        return f'{estado} {datos["cancion"]}{artista}.'

    def cancion_actual(self):
        return self.texto_reproduccion(self.reproduccion())
