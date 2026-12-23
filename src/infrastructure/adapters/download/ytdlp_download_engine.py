import logging
import os
import re
import threading
import time
from typing import Any, Callable, Dict, List, Optional, cast

import yt_dlp
from yt_dlp.utils import DownloadCancelled, download_range_func

from src.domain.entities.download_task import DownloadTask, DownloadState
from src.domain.entities.format_option import DownloadType, FormatOption
from src.domain.exceptions.domain_exceptions import (
    FormatNotFoundError,
    InvalidUrlError,
    QualityDegradationError,
)
from src.domain.events.domain_events import (
    DownloadProgressChangedEvent,
    DownloadCompletedEvent,
    DownloadFailedEvent,
    DownloadPausedEvent,
    DownloadResumedEvent,
    DownloadCancelledEvent,
)
from src.domain.entities.subtitle import SubtitleConfig, SubtitleMode
from src.domain.ports.download_engine import IDownloadEngine
from src.domain.ports.download_repository import IDownloadRepository
from src.domain.services.error_classifier import ErrorClassifier
from src.domain.services.format_normalizer import FormatNormalizer
from src.domain.services.quality_validator import QualityValidator, QualityMatchStatus
from src.infrastructure.adapters.media.ffmpeg_adapter import FFmpegProcessAdapter, CancelledOperationError
from src.infrastructure.adapters.media.js_runtime_detector import detect_js_runtimes
# Re-exportado como parte de la API pública del motor (lo usan las pruebas de subtítulos).
from src.infrastructure.adapters.media.subtitle_extractor import (
    extract_subtitle_tracks as extract_subtitle_tracks,
)
from src.infrastructure.adapters.platforms.browser_detector import (
    BrowserSession,
    detect_active_browser_session,
    get_first_available_browser,
)
from src.infrastructure.adapters.platforms.youtube_client_strategy import (
    NATIVE_FALLBACK_CLIENTS,
    YOUTUBE_NAMESPACE,
    build_youtube_extractor_args,
    get_fallback_clients,
)
from src.infrastructure.event_bus.in_process_event_bus import InProcessEventBus



logger = logging.getLogger(__name__)

_SAFE_FORMAT_ID_RE = re.compile(r"^[a-zA-Z0-9_\-]+$")
_SUPPORTED_AUDIO_OUTPUT_FORMATS = ("mp3", "m4a", "wav", "flac", "opus")


def apply_subtitle_options(

    ydl_opts: Dict[str, Any],
    subtitle_config: Optional[SubtitleConfig],
) -> Dict[str, Any]:
    """Aplica parámetros de subtítulos a las opciones de YoutubeDL."""
    if not subtitle_config or subtitle_config.mode == SubtitleMode.NONE:
        return ydl_opts

    if not subtitle_config.language_code:
        return ydl_opts

    lang = subtitle_config.language_code
    ydl_opts["subtitleslangs"] = [lang]

    if subtitle_config.is_auto_generated:
        ydl_opts["writeautomaticsub"] = True
    else:
        ydl_opts["writesubtitles"] = True

    if subtitle_config.mode == SubtitleMode.EMBED:
        raw_pps = ydl_opts.get("postprocessors")
        pps: List[Dict[str, Any]] = cast(List[Dict[str, Any]], raw_pps) if isinstance(raw_pps, list) else []
        ydl_opts["postprocessors"] = pps
        pps.append({
            "key": "FFmpegEmbedSubtitle",
            "already_have_subtitle": False,
        })
    elif subtitle_config.mode == SubtitleMode.EXTERNAL:
        raw_pps = ydl_opts.get("postprocessors")
        pps = cast(List[Dict[str, Any]], raw_pps) if isinstance(raw_pps, list) else []
        ydl_opts["postprocessors"] = pps
        pps.append({
            "key": "FFmpegSubtitlesConvertor",
            "format": "srt",
        })

    return ydl_opts


class YtDlpDownloadEngine(IDownloadEngine):
    """Motor de descargas real basado en yt-dlp como librería."""

    def __init__(
        self,
        event_bus: Optional[InProcessEventBus] = None,
        ffmpeg_adapter: Optional[FFmpegProcessAdapter] = None,
        repository: Optional[IDownloadRepository] = None,
        ydl_factory: Optional[Callable[..., Any]] = None,
        cookies_from_browser: Optional[str] = None,
        cookiefile: Optional[str] = None,
        rate_limit_bytes: Optional[int] = None,
        concurrent_fragments: int = 4,
    ) -> None:
        self.event_bus = event_bus
        self.ffmpeg_adapter = ffmpeg_adapter or FFmpegProcessAdapter()
        self.repository = repository
        self._ydl_factory: Callable[..., Any] = ydl_factory or yt_dlp.YoutubeDL
        self.cookies_from_browser: Optional[str] = (
            cookies_from_browser.strip() if cookies_from_browser and cookies_from_browser.strip() else None
        )
        self.cookiefile: Optional[str] = (
            cookiefile.strip() if cookiefile and cookiefile.strip() else None
        )
        self.rate_limit_bytes: Optional[int] = rate_limit_bytes
        self.concurrent_fragments: int = max(1, min(8, int(concurrent_fragments)))

        self._cancel_tokens: Dict[str, threading.Event] = {}
        self._pause_tokens: Dict[str, threading.Event] = {}
        self._threads: Dict[str, threading.Thread] = {}
        self._lock = threading.Lock()
        self._session: Optional[BrowserSession] = None
        self._session_resolved: bool = False

    def _automatic_session(self) -> Optional[BrowserSession]:
        """Sesion de navegador disponible para vincular automaticamente.

        La deteccion se cachea: leer el arbol de perfiles del navegador en cada
        descarga es trabajo de disco innecesario.
        """
        if self._session_resolved:
            return self._session
        self._session_resolved = True
        try:
            self._session = detect_active_browser_session()
        except Exception:  # noqa: BLE001 - deteccion opcional: nunca debe romper
            logger.debug("No se pudo detectar la sesion del navegador.", exc_info=True)
            self._session = None
        return self._session

    def _apply_js_runtimes(self, opts: Dict[str, Any]) -> None:
        """Habilita los runtimes JS detectados (retos de firma de YouTube)."""
        runtimes = detect_js_runtimes()
        if runtimes:
            opts["js_runtimes"] = runtimes

    def _apply_cookie_source(self, opts: Dict[str, Any]) -> None:
        """Define el origen de las cookies de la extraccion.

        Prioridad: archivo cookies.txt > navegador configurado > sesion
        automatica del navegador detectado (perfil activo y almacen legible).
        """
        if self.cookiefile and os.path.isfile(self.cookiefile):
            opts["cookiefile"] = self.cookiefile
            return
        if self.cookies_from_browser:
            opts["cookiesfrombrowser"] = (self.cookies_from_browser,)
            return
        session = self._automatic_session()
        if session is not None and session.usable:
            opts["cookiesfrombrowser"] = (
                (session.browser, session.profile) if session.profile else (session.browser,)
            )

    def set_concurrent_fragments(self, fragments: int) -> None:
        """Actualiza el número de fragmentos concurrentes para descargas DASH/HLS (1 a 8)."""
        with self._lock:
            self.concurrent_fragments = max(1, min(8, int(fragments)))

    def set_rate_limit(self, limit_bytes: Optional[int]) -> None:
        """Actualiza el límite de velocidad en bytes por segundo (None o 0 para sin límite)."""
        with self._lock:
            self.rate_limit_bytes = limit_bytes if limit_bytes and limit_bytes > 0 else None

    def set_cookies_from_browser(self, browser: Optional[str]) -> None:
        """Actualiza dinámicamente el navegador configurado para extracción de cookies."""
        with self._lock:
            self.cookies_from_browser = (
                browser.strip() if browser and browser.strip() else None
            )

    def set_cookie_file(self, cookiefile: Optional[str]) -> None:
        """Actualiza dinámicamente la ruta del archivo de cookies (cookies.txt)."""
        with self._lock:
            self.cookiefile = (
                cookiefile.strip() if cookiefile and cookiefile.strip() else None
            )

    # Estrategias de player_client para yt-dlp (extractores que las soportan, p. ej.
    # YouTube). Cuando la plataforma restringe el cliente por defecto ("Sign in to
    # confirm you're not a bot"), se alterna el cliente entre reintentos igual que
    # hace el análisis (base_platform_adapter.CLIENT_STRATEGIES).
    #
    # La primera estrategia es el fallback NATIVO de yt-dlp: una sola extracción
    # en la que yt-dlp prueba web_embedded -> ios -> android -> web y fusiona
    # sus formatos. Es la misma política que usa el análisis, de modo que la
    # descarga puede bajar exactamente las calidades que el análisis prometió.
    DOWNLOAD_CLIENT_STRATEGIES: List[Optional[List[str]]] = [
        NATIVE_FALLBACK_CLIENTS,  # fallback nativo: yt-dlp fusiona los formatos
        None,                     # defaults de yt-dlp
        ["web_embedded"],         # cliente de embed (no exige PO token)
        ["android_vr"],           # cliente Android VR: no exige runtime JS ni sesion
        ["android"],              # cliente Android
    ]

    # Para descargas de audio/MP3 no se necesita fusionar ladders 4K de 5-6 clientes:
    # `android_vr` no exige runtime JS ni descarga de página web y entrega el audio
    # completo en 1 sola petición. Si falla (ej. video restringido), cae al fallback
    # nativo multi-cliente completo.
    AUDIO_CLIENT_STRATEGIES: List[Optional[List[str]]] = [
        ["android_vr"],
        NATIVE_FALLBACK_CLIENTS,
        None,
        ["web_embedded"],
        ["android"],
    ]

    PROBE_CLIENT_STRATEGIES: List[Optional[List[str]]] = [
        NATIVE_FALLBACK_CLIENTS,
        None,
        ["web_embedded"],
        ["android_vr"],
        ["android"],
        ["mweb"],
    ]

    @staticmethod
    def _is_cookie_read_error(err: Exception) -> bool:
        """Detecta fallo al leer el almacén de cookies del navegador (abierto / DPAPI)."""
        low = str(err).lower()
        return (
            ("could not copy" in low and "cookie" in low)
            or "dpapi" in low
            or ("could not find" in low and "cookie" in low)
        )

    @staticmethod
    def _apply_clients(opts: Dict[str, Any], clients: Optional[List[str]]) -> Dict[str, Any]:
        """Aplica la politica de clientes de YouTube a las opciones de yt-dlp.

        Reutiliza exactamente la misma politica que el análisis
        (``youtube_client_strategy.build_youtube_extractor_args``): mismo
        ``player_client`` y mismo ``player_skip``.

        Si las opciones llevan cookies, se usa la lista AUTENTICADA de clientes
        (incluye ``web_creator``, que exige iniciar sesion) en lugar de la
        anonima: es la lista con la que el analisis prometio las calidades.
        """
        if clients and clients == list(NATIVE_FALLBACK_CLIENTS):
            if opts.get("cookiefile") or opts.get("cookiesfrombrowser"):
                clients = get_fallback_clients(authenticated=True)
        youtube_args = build_youtube_extractor_args(clients)
        if youtube_args:
            # Se construye un dict nuevo:(opts) es una copia superficial y
            # mutar el extractor_args compartido contaminaria el resto.
            extractor_args = dict(opts.get("extractor_args") or {})
            extractor_args[YOUTUBE_NAMESPACE] = youtube_args
            opts["extractor_args"] = extractor_args
        return opts

    def download(self, task: DownloadTask) -> None:
        task_id = task.id.value
        cancel_token = threading.Event()
        pause_token = threading.Event()
        with self._lock:
            self._cancel_tokens[task_id] = cancel_token
            self._pause_tokens[task_id] = pause_token

        thread = threading.Thread(target=self._run, args=(task, cancel_token, pause_token), daemon=True)
        with self._lock:
            self._threads[task_id] = thread
        thread.start()

    def pause(self, task: DownloadTask) -> None:
        task_id = task.id.value
        if task_id in self._pause_tokens:
            self._pause_tokens[task_id].set()
        if self.event_bus:
            self.event_bus.publish(DownloadPausedEvent(task_id=task_id))

    def resume(self, task: DownloadTask) -> None:
        task_id = task.id.value
        if task_id in self._pause_tokens:
            self._pause_tokens[task_id].clear()
        if self.event_bus:
            self.event_bus.publish(DownloadResumedEvent(task_id=task_id))

    def cancel(self, task: DownloadTask) -> None:
        task_id = task.id.value
        if task_id in self._cancel_tokens:
            self._cancel_tokens[task_id].set()
        if self.event_bus:
            self.event_bus.publish(DownloadCancelledEvent(task_id=task_id))

    def _run(self, task: DownloadTask, cancel_token: threading.Event, pause_token: threading.Event) -> None:
        task_id = task.id.value
        try:
            self._do_download(task, cancel_token, pause_token)
        except (DownloadCancelled, CancelledOperationError) as ex:
            logger.info(f"Descarga {task_id} cancelada por el usuario: {ex}")
            self._cleanup_task_files(task.destination_path)
            try:
                task.transition_to(DownloadState.CANCELLED)
            except Exception:
                task.status = DownloadState.CANCELLED
            self._save(task)
        except Exception as ex:
            logger.error(f"Error durante la descarga de la tarea {task_id}: {ex}", exc_info=True)
            # Protección: Si el archivo final existe y tiene tamaño válido en disco,
            # la transferencia se completó. Un fallo secundario menor (ej. postprocesado de
            # subtítulos o metadatos) NO debe borrar el video ni convertir la tarea en FAILED.
            final_exists = bool(
                task.destination_path
                and os.path.isfile(task.destination_path)
                and os.path.getsize(task.destination_path) > 0
            )
            if final_exists:
                logger.warning(
                    f"Tarea {task_id}: Ocurrió una advertencia post-descarga ({ex}), pero el "
                    f"archivo útil existe en disco ({task.destination_path}). Se conserva intacto."
                )
                warning_msg = f"Descarga completada con aviso: {ex}"
                task.quality_warning = warning_msg
                task.complete()
                self._save(task)
                if self.event_bus:
                    self.event_bus.publish(
                        DownloadCompletedEvent(
                            task_id=task_id,
                            destination_path=task.destination_path,
                            total_bytes=os.path.getsize(task.destination_path),
                            warning_message=warning_msg,
                            is_degraded=True,
                        )
                    )
            else:
                self._cleanup_task_files(task.destination_path)
                if isinstance(ex, (FormatNotFoundError, QualityDegradationError, InvalidUrlError)):
                    friendly_err = str(ex)
                else:
                    plat_name = task.media.url.detect_platform() if task.media and task.media.url else ""
                    classified = ErrorClassifier.classify(ex, platform_name=plat_name)
                    friendly_err = classified.user_message
                    if classified.technical_detail and classified.technical_detail != classified.user_message:
                        friendly_err += f" [{classified.technical_detail}]"
                    if classified.suggestion:
                        friendly_err += f" · Sugerencia: {classified.suggestion}"
                try:
                    task.fail(friendly_err)
                except Exception:
                    task.status = DownloadState.FAILED
                    task.error_message = friendly_err
                self._save(task)
                if self.event_bus:
                    self.event_bus.publish(DownloadFailedEvent(task_id=task_id, error_message=friendly_err))
        finally:
            with self._lock:
                self._cancel_tokens.pop(task_id, None)
                self._pause_tokens.pop(task_id, None)
                self._threads.pop(task_id, None)

    def _do_download(self, task: DownloadTask, cancel_token: threading.Event, pause_token: threading.Event) -> None:
        fmt = task.selected_format
        dest_dir, base, _ = self._split_destination(task.destination_path)
        os.makedirs(dest_dir, exist_ok=True)

        self._validate_destination_path(task.destination_path)

        is_audio = fmt.is_audio_only or fmt.download_type == DownloadType.AUDIO

        if is_audio:
            self._download_audio(task, dest_dir, base, cancel_token, pause_token)
        else:
            self._download_video(task, dest_dir, base, cancel_token, pause_token)

    def _download_audio(
        self,
        task: DownloadTask,
        dest_dir: str,
        base: str,
        cancel_token: threading.Event,
        pause_token: threading.Event,
    ) -> None:
        fmt = task.selected_format
        _, dest_ext = os.path.splitext(task.destination_path)
        dest_ext_clean = dest_ext.lstrip(".").lower()
        raw_explicit_fmt = (fmt.target_audio_format or "").lower()
        explicit_fmt = raw_explicit_fmt if raw_explicit_fmt in _SUPPORTED_AUDIO_OUTPUT_FORMATS else ""

        if task.audio_preset:
            preset_fmt = task.audio_preset.extension.lower()
            raw_preset_br = task.audio_preset.bitrate
            preset_br = int(raw_preset_br.replace("k", "")) if raw_preset_br else 320
            if explicit_fmt and explicit_fmt != preset_fmt and dest_ext_clean == explicit_fmt:
                # El formato elegido en Inicio/destino (ej. M4A/WAV) tiene prioridad
                # sobre un preset por defecto desincronizado (ej. MP3_320K).
                target_fmt = explicit_fmt
                bitrate = fmt.target_audio_bitrate or 192
            else:
                target_fmt = preset_fmt
                if explicit_fmt == preset_fmt and fmt.target_audio_bitrate:
                    bitrate = fmt.target_audio_bitrate
                else:
                    bitrate = preset_br
        else:
            target_fmt = (
                explicit_fmt
                or (dest_ext_clean if dest_ext_clean in _SUPPORTED_AUDIO_OUTPUT_FORMATS else "mp3")
            )
            bitrate = fmt.target_audio_bitrate or 192

        # Garantizar siempre que la extensión del archivo destino coincida con el
        # códec objetivo para evitar errores de contenedor en FFmpeg (ej. mp3 en .m4a).
        expected_ext = f".{target_fmt}"
        root_dest, current_ext = os.path.splitext(task.destination_path)
        if current_ext.lower() != expected_ext:
            task.destination_path = root_dest + expected_ext

        safe_base = base.replace("%", "%%")
        source_tmpl = os.path.join(dest_dir, safe_base + ".audio_src.%(ext)s")
        opts = self._build_base_opts(source_tmpl, task.id.value, cancel_token, pause_token)
        opts["format"] = "bestaudio/best"
        opts["http_chunk_size"] = 2 * 1024 * 1024  # 2 MB: evita estrangulamiento de YouTube en audio
        if task.time_range:
            try:
                opts["download_ranges"] = download_range_func(
                    [],
                    cast(Any, [(task.time_range.start_seconds, task.time_range.end_seconds or float("inf"))]),
                )
                opts["force_keyframes_at_cuts"] = True
            except Exception as e:
                logger.debug(f"No se pudo asignar download_ranges en opts: {e}")

        # Descargar la miniatura en paralelo con el audio para no añadir latencia secuencial.
        thumb_holder: Dict[str, Optional[str]] = {"path": None}
        thumb_thread: Optional[threading.Thread] = None
        if task.embed_thumbnail and task.media and task.media.thumbnail_url:
            thumb_url = task.media.thumbnail_url

            def _fetch_thumb_worker() -> None:
                try:
                    from src.infrastructure.adapters.media.thumbnail_fetcher import fetch_thumbnail
                    thumb_bytes = fetch_thumbnail(thumb_url)
                    if thumb_bytes:
                        thumb_ext = ".jpg"
                        if thumb_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
                            thumb_ext = ".png"
                        elif len(thumb_bytes) >= 12 and thumb_bytes[:4] == b"RIFF" and thumb_bytes[8:12] == b"WEBP":
                            thumb_ext = ".webp"
                        path = os.path.join(dest_dir, f"{base}_thumb{thumb_ext}")
                        with open(path, "wb") as fh:
                            fh.write(thumb_bytes)
                        thumb_holder["path"] = path
                except Exception as ex:
                    logger.warning(f"No se pudo descargar la miniatura para incrustar: {ex}")

            thumb_thread = threading.Thread(target=_fetch_thumb_worker, daemon=True)
            thumb_thread.start()

        info: Optional[Dict[str, Any]] = None
        last_error: Optional[Exception] = None
        cookie_read_failed = False
        for clients in self.AUDIO_CLIENT_STRATEGIES:
            attempt_opts = self._apply_clients(dict(opts), clients)
            ydl = self._ydl_factory(attempt_opts)
            try:
                info = ydl.extract_info(task.media.url.value, download=True)
                break
            except DownloadCancelled:
                raise
            except Exception as ex:
                last_error = ex
                logger.warning(f"Descarga de audio falló con clientes {clients or 'default'}: {ex}")
                if self._is_cookie_read_error(ex) and opts.get("cookiesfrombrowser"):
                    cookie_read_failed = True
                    logger.info(
                        "Error al leer cookies del navegador en descarga de audio; "
                        "reintentando sin cookies del navegador."
                    )
                    opts.pop("cookiesfrombrowser", None)
                    retry_opts = self._apply_clients(dict(opts), clients)
                    ydl_retry = self._ydl_factory(retry_opts)
                    try:
                        info = ydl_retry.extract_info(task.media.url.value, download=True)
                        break
                    except DownloadCancelled:
                        raise
                    except Exception as retry_ex:
                        last_error = retry_ex
                        logger.warning(f"Reintento de audio sin cookies falló: {retry_ex}")
                    finally:
                        try:
                            ydl_retry.close()
                        except Exception:
                            pass
            finally:
                try:
                    ydl.close()
                except Exception:
                    pass
        if (
            info is None
            and last_error
            and not cookie_read_failed
            and not opts.get("cookiesfrombrowser")
            and not opts.get("cookiefile")
        ):
            plat_name = task.media.url.detect_platform() if task.media and task.media.url else ""
            if ErrorClassifier.classify(last_error, platform_name=plat_name).is_cookie_recoverable:
                auto_browser = get_first_available_browser()
                if auto_browser:
                    logger.info(f"Reintentando descarga de audio con sesión del navegador '{auto_browser}'")
                    fallback_opts = dict(opts)
                    fallback_opts["cookiesfrombrowser"] = (auto_browser,)
                    ydl = self._ydl_factory(fallback_opts)
                    try:
                        info = ydl.extract_info(task.media.url.value, download=True)
                    except Exception as auto_ex:
                        logger.warning(f"Reintento de audio con navegador {auto_browser} falló: {auto_ex}")
                    finally:
                        try:
                            ydl.close()
                        except Exception:
                            pass

        if info is None:
            raise last_error or RuntimeError("La descarga de audio falló tras agotar las estrategias de cliente.")


        source_path = self._resolve_final_path(info, dest_dir, base + ".audio_src")
        if not source_path or not os.path.exists(source_path):
            raise RuntimeError("No se pudo obtener la pista de audio fuente de yt-dlp.")
        if os.path.getsize(source_path) <= 0:
            raise RuntimeError("La pista de audio fuente se descargó vacía (0 bytes).")

        title = task.media.title if task.media else None
        artist = task.media.author if task.media else None
        if thumb_thread is not None:
            thumb_thread.join(timeout=3.0)
        thumbnail_path = thumb_holder["path"]

        if self.event_bus:
            self.event_bus.publish(
                DownloadProgressChangedEvent(
                    task_id=task.id.value,
                    progress_percent=95.0,
                    downloaded_bytes=0,
                    total_bytes=0,
                    speed_bps=0.0,
                    eta_seconds=0,
                )
            )

        try:
            if hasattr(self.ffmpeg_adapter, "convert_audio_with_metadata_sync"):
                self.ffmpeg_adapter.convert_audio_with_metadata_sync(
                    input_path=source_path,
                    output_path=task.destination_path,
                    audio_format=target_fmt,
                    bitrate_kbps=bitrate,
                    thumbnail_path=thumbnail_path,
                    title=title,
                    artist=artist,
                    cancel_event=cancel_token,
                )
            else:
                self.ffmpeg_adapter.extract_audio_sync(
                    input_path=source_path,
                    output_path=task.destination_path,
                    audio_format=target_fmt,
                    bitrate_kbps=bitrate,
                    cancel_event=cancel_token,
                )
        finally:
            if thumbnail_path and os.path.exists(thumbnail_path):
                self._cleanup_file(thumbnail_path)

        self._cleanup_file(source_path)
        self._cleanup_file(source_path + ".part")
        self._cleanup_task_files(task.destination_path)

        size = os.path.getsize(task.destination_path)
        logger.info(f"AUDIO {target_fmt}@{bitrate}k completado: {size} bytes")

        task.downloaded_bytes = size
        task.total_bytes = size
        task.progress_percent = 100.0
        task.complete()
        self._save(task)

        if self.event_bus:
            self.event_bus.publish(
                DownloadCompletedEvent(
                    task_id=task.id.value,
                    destination_path=task.destination_path,
                    total_bytes=size,
                )
            )

    def _download_video(
        self,
        task: DownloadTask,
        dest_dir: str,
        base: str,
        cancel_token: threading.Event,
        pause_token: threading.Event,
    ) -> None:
        fmt = task.selected_format
        url = task.media.url.value
        requested_height = fmt.height or 0
        requested_label = f"{requested_height}p" if requested_height else "Mejor calidad"

        # ── Fase 1: Sondear formatos disponibles (sin descargar) ──
        available_heights: List[int] = []
        try:
            probe_info = self._probe_available_formats(url, cancel_token)
            available_heights = self._extract_available_video_heights(probe_info)
        except DownloadCancelled:
            raise
        except Exception as ex:
            logger.warning(
                f"No se pudieron sondear formatos del servidor ({ex}). "
                f"Se continuará con la descarga directa."
            )

        # ── Fase 2: Validar que la resolución solicitada existe ──
        if requested_height and not fmt.is_best_quality and available_heights:
            self._validate_format_availability(requested_height, available_heights)

        if available_heights:
            logger.info(
                f"Solicitado={requested_label} | "
                f"Formatos disponibles en servidor: {', '.join(str(h)+'p' for h in available_heights)}"
            )
        else:
            logger.info(f"Solicitado={requested_label} | (sin sondeo previo)")

        # ── Fase 3: Descargar ──
        safe_base = base.replace("%", "%%")
        opts = self._build_base_opts(
            os.path.join(dest_dir, safe_base + ".%(ext)s"),
            task.id.value, cancel_token, pause_token,
        )
        opts["format"] = self._build_video_format_spec(fmt)
        opts["merge_output_format"] = "mp4"
        opts["allow_multi_streams"] = True
        if task.time_range:
            try:
                opts["download_ranges"] = download_range_func(
                    [],
                    cast(Any, [(task.time_range.start_seconds, task.time_range.end_seconds or float("inf"))]),
                )
                opts["force_keyframes_at_cuts"] = True
            except Exception as e:
                logger.debug(f"No se pudo asignar download_ranges en opts: {e}")

        apply_subtitle_options(opts, task.subtitle_config)

        info: Optional[Dict[str, Any]] = None
        last_dl_error: Optional[Exception] = None
        cookie_read_failed = False
        total_attempts = len(self.DOWNLOAD_CLIENT_STRATEGIES)
        for attempt, clients in enumerate(self.DOWNLOAD_CLIENT_STRATEGIES):
            if attempt > 0:
                delay = 3.0 if attempt == 1 else 5.0
                logger.info(f"Reintento de descarga {attempt + 1}/{total_attempts} tras {delay}s")
                time.sleep(delay)
            attempt_opts = self._apply_clients(dict(opts), clients)
            extractor_args_obj = attempt_opts.get("extractor_args")
            extractor_args_dict: Dict[str, Any] = (
                cast(Dict[str, Any], extractor_args_obj) if isinstance(extractor_args_obj, dict) else {}
            )
            yt_args_obj = extractor_args_dict.get("youtube")
            yt_args_dict: Dict[str, Any] = (
                cast(Dict[str, Any], yt_args_obj) if isinstance(yt_args_obj, dict) else {}
            )
            clients_used = yt_args_dict.get("player_client")
            if clients_used:
                logger.info(f"Intento {attempt + 1}/{total_attempts} con player_client={clients_used}")
            ydl = self._ydl_factory(attempt_opts)
            try:
                info = ydl.extract_info(url, download=True)
                break
            except DownloadCancelled:
                raise
            except Exception as ex:
                last_dl_error = ex
                logger.warning(f"Intento de descarga {attempt + 1} falló: {ex}")
                if self._is_cookie_read_error(ex) and opts.get("cookiesfrombrowser"):
                    cookie_read_failed = True
                    logger.info(
                        "Error al leer cookies del navegador en descarga de video; "
                        "reintentando sin cookies del navegador."
                    )
                    opts.pop("cookiesfrombrowser", None)
                    retry_opts = self._apply_clients(dict(opts), clients)
                    ydl_retry = self._ydl_factory(retry_opts)
                    try:
                        info = ydl_retry.extract_info(url, download=True)
                        break
                    except DownloadCancelled:
                        raise
                    except Exception as retry_ex:
                        last_dl_error = retry_ex
                        logger.warning(f"Reintento de video sin cookies falló: {retry_ex}")
                    finally:
                        try:
                            ydl_retry.close()
                        except Exception:
                            pass
            finally:
                try:
                    ydl.close()
                except Exception:
                    pass

        if (
            info is None
            and last_dl_error
            and not cookie_read_failed
            and not opts.get("cookiesfrombrowser")
            and not opts.get("cookiefile")
        ):
            plat_name = task.media.url.detect_platform() if task.media and task.media.url else ""
            if ErrorClassifier.classify(last_dl_error, platform_name=plat_name).is_cookie_recoverable:
                auto_browser = get_first_available_browser()
                if auto_browser:
                    logger.info(f"Reintentando descarga de video con sesión del navegador '{auto_browser}'")
                    fallback_opts = dict(opts)
                    fallback_opts["cookiesfrombrowser"] = (auto_browser,)
                    ydl = self._ydl_factory(fallback_opts)
                    try:
                        info = ydl.extract_info(url, download=True)
                    except Exception as auto_ex:
                        logger.warning(f"Reintento de video con navegador {auto_browser} falló: {auto_ex}")
                    finally:
                        try:
                            ydl.close()
                        except Exception:
                            pass

        if info is None:
            raise last_dl_error or RuntimeError("La descarga falló tras 3 intentos.")


        # ── Fase 4: Resolver y renombrar archivo final ──
        final_path = self._resolve_final_path(info, dest_dir, base)
        if not final_path or not os.path.exists(final_path):
            raise RuntimeError("El archivo de video final no fue generado por yt-dlp.")
        if os.path.getsize(final_path) <= 0:
            raise RuntimeError("El archivo de video final se generó vacío (0 bytes).")

        final_path = self._canonicalize_final_path(final_path, task)
        self._cleanup_task_files(task.destination_path)

        # ── Fase 5: Validar calidad descargada ──
        size = os.path.getsize(final_path)
        probe = self.ffmpeg_adapter.probe_streams(final_path)
        probe_video = probe.get("video")
        probe_audio = probe.get("audio")
        video_info: Dict[str, Any] = cast(Dict[str, Any], probe_video) if isinstance(probe_video, dict) else {}
        audio_info: Dict[str, Any] = cast(Dict[str, Any], probe_audio) if isinstance(probe_audio, dict) else {}
        actual_height = video_info.get("height")
        video_codec = video_info.get("codec")
        audio_codec = audio_info.get("codec")
        actual_fps = video_info.get("fps")

        actual_label = f"{actual_height}p" if actual_height else "desconocida"
        if isinstance(actual_fps, (int, float)) and actual_fps:
            actual_label += f"@{int(actual_fps)}fps"

        # ── Fase 5: Validación técnica de calidad y estado final ──
        validation = QualityValidator.validate_video_quality(fmt, probe)
        if validation.status == QualityMatchStatus.DEGRADED:
            task.quality_warning = validation.message
            logger.warning(f"Descarga {task.id.value} completada con {task.quality_warning}")
        else:
            task.quality_warning = None
        task.complete()

        logger.info(
            f"VIDEO solicitado={requested_label} final={actual_label} "
            f"video={video_codec} audio={audio_codec} contenedor={os.path.splitext(final_path)[1]} tamaño={size}"
        )

        # ── Fase 6: Completar tarea ──
        task.downloaded_bytes = size
        task.total_bytes = size
        task.progress_percent = 100.0
        self._save(task)

        if self.event_bus:
            self.event_bus.publish(
                DownloadCompletedEvent(
                    task_id=task.id.value,
                    destination_path=task.destination_path,
                    total_bytes=size,
                    warning_message=task.quality_warning or "",
                    is_degraded=bool(task.quality_warning),
                )
            )

    @staticmethod
    def _sanitize_format_id(raw: str) -> str:
        """Sanitiza un format_id para evitar inyección en el spec de yt-dlp.

        Solo permite caracteres alfanuméricos, guiones y guiones bajos.
        Si el format_id contiene caracteres peligrosos, retorna cadena vacía.
        """
        if not raw or not _SAFE_FORMAT_ID_RE.match(raw):
            return ""
        return raw

    @staticmethod
    def _validate_destination_path(destination_path: str) -> None:
        """Valida que la ruta de destino no contenga traversal peligroso ni rutas UNC.

        Verifica que la ruta resuelta no escape de directorios del sistema ni intente
        coerción de tráfico de red UNC.
        """
        if destination_path.startswith(("\\\\", "//")):
            raise RuntimeError(
                f"Rutas de red UNC no permitidas por seguridad: '{destination_path}'"
            )
        abs_path = os.path.abspath(destination_path)
        if os.name == "nt":
            lower = abs_path.lower().replace("\\", "/")
            blocked = (
                "/windows/", "/windows/system32/", "/program files/",
                "/programdata/", "/$recycle.bin/",
            )
            for b in blocked:
                if lower.startswith(b) or b in lower:
                    raise RuntimeError(
                        f"La ruta de destino '{destination_path}' apunta a una ubicación del sistema."
                    )

    @staticmethod
    def _build_video_format_spec(fmt: FormatOption) -> str:
        """Construye la especificación de formato para yt-dlp.

        PRINCIPIO: la RESOLUCIÓN MANDA; el contenedor/codec es preferencia
        secundaria. Las versiones anteriores anteponían selectores
        [vcodec^=avc1], lo que hacía que yt-dlp sacrificara resolución para
        satisfacer el codec (ej. 1080p pedido → 480p avc1 entregado, archivos
        "degradados" de pocos MB). Ahora los filtros de codec están prohibidos
        dentro de los selectores de altura y `merge_output_format=mp4` se
        encarga del contenedor final vía FFmpeg a bitrate completo.

        Cadena para "Mejor calidad" (sin límite de altura — resuelve
        dinámicamente al máximo REAL del servidor, nunca fuerza 2160p):
          1. bestvideo+bestaudio            → máximo real disponible
          2. bestvideo[ext=mp4]+bestaudio[ext=m4a] → par mp4 si aplica
          3. best[ext=mp4]                  → progresivo mp4
          4. best                           → último recurso

        Cadena con altura solicitada h:
          1. format_id crudo + bestaudio (si el ID es numérico real)
          2. bestvideo altura EXACTA h (+ bestaudio m4a / cualquier audio)
          3. bestvideo altura <= h (red de seguridad, SIN filtro de codec)
          4. cadena "Mejor calidad"
        """
        best_chain = (
            "bestvideo+bestaudio"
            "/bestvideo[ext=mp4]+bestaudio[ext=m4a]"
            "/best[ext=mp4]"
            "/best"
        )

        if fmt.is_best_quality or fmt.format_id == "best_quality":
            return best_chain

        is_raw_id = fmt.format_id and fmt.format_id.isdigit()
        safe_id = YtDlpDownloadEngine._sanitize_format_id(fmt.format_id) if fmt.format_id else ""

        if fmt.height and fmt.height > 0:
            h = fmt.height
            exact = (
                f"bestvideo[height={h}]+bestaudio[ext=m4a]"
                f"/bestvideo[height={h}]+bestaudio"
            )
            capped = (
                f"bestvideo[height<={h}]+bestaudio[ext=m4a]"
                f"/bestvideo[height<={h}]+bestaudio"
            )
            if is_raw_id and safe_id:
                return (
                    f"{safe_id}+bestaudio"
                    f"/{safe_id}+bestaudio[ext=m4a]"
                    f"/{exact}"
                    f"/{capped}"
                    f"/{best_chain}"
                )
            if safe_id and not fmt.is_video_only:
                # Formato progresivo con ID alfanumerico (ej. Facebook 'hd'/'sd'):
                # ya incluye audio, se selecciona directamente sin combinaciones de merge.
                return (
                    f"{safe_id}"
                    f"/{exact}"
                    f"/{capped}"
                    f"/best"
                )
            return f"{exact}/{capped}/{best_chain}"

        if is_raw_id and safe_id:
            return f"{safe_id}/{best_chain}"

        if safe_id and not fmt.is_video_only:
            return f"{safe_id}/best"

        return best_chain

    def _probe_available_formats(self, url: str, cancel_token: threading.Event) -> Dict[str, Any]:
        """Sondea los formatos disponibles en el servidor sin descargar.

        Recorre las mismas estrategias de player_client que el análisis y acepta
        la primera respuesta con formatos de medios reales (no solo storyboards),
        de modo que la pre-validación también funciona cuando la plataforma
        restringe el cliente por defecto.
        """
        if cancel_token.is_set():
            raise DownloadCancelled("Descarga cancelada por el usuario.")

        base_opts: Dict[str, Any] = {
            "quiet": True,
            "no_warnings": True,
            "no_color": True,
            "skip_download": True,
            "noplaylist": True,
            "format": "all",
            "socket_timeout": 30,
            "remote_components": ["ejs:github"],
            "ffmpeg_location": self.ffmpeg_adapter.get_ffmpeg_executable(),
        }
        self._apply_js_runtimes(base_opts)
        self._apply_cookie_source(base_opts)
        first_error: Optional[Exception] = None
        for clients in self.PROBE_CLIENT_STRATEGIES:
            ydl = self._ydl_factory(self._apply_clients(dict(base_opts), clients))
            try:
                raw_info = ydl.extract_info(url, download=False)
                info: Dict[str, Any] = cast(Dict[str, Any], raw_info) if isinstance(raw_info, dict) else {}
                raw_formats = info.get("formats")
                formats: List[Dict[str, Any]] = (
                    [cast(Dict[str, Any], f) for f in raw_formats if isinstance(f, dict)]
                    if isinstance(raw_formats, list)
                    else []
                )
                if any(not FormatNormalizer.is_auxiliary_format(f) for f in formats):
                    return info
                if first_error is None:
                    first_error = RuntimeError(
                        f"el servidor no entregó formatos de medios reales con clientes {clients or 'default'}"
                    )
            except DownloadCancelled:
                raise
            except Exception as ex:
                if first_error is None:
                    first_error = ex
                if self._is_cookie_read_error(ex) and base_opts.get("cookiesfrombrowser"):
                    base_opts.pop("cookiesfrombrowser", None)
                    ydl_retry = self._ydl_factory(self._apply_clients(dict(base_opts), clients))
                    try:
                        retry_raw = ydl_retry.extract_info(url, download=False)
                        retry_info: Dict[str, Any] = (
                            cast(Dict[str, Any], retry_raw) if isinstance(retry_raw, dict) else {}
                        )
                        retry_raw_fmts = retry_info.get("formats")
                        retry_fmts: List[Dict[str, Any]] = (
                            [cast(Dict[str, Any], f) for f in retry_raw_fmts if isinstance(f, dict)]
                            if isinstance(retry_raw_fmts, list)
                            else []
                        )
                        if any(not FormatNormalizer.is_auxiliary_format(f) for f in retry_fmts):
                            return retry_info
                    except DownloadCancelled:
                        raise
                    except Exception:
                        pass
                    finally:
                        try:
                            ydl_retry.close()
                        except Exception:
                            pass
            finally:
                try:
                    ydl.close()
                except Exception:
                    pass
        raise first_error or RuntimeError("No se pudieron sondear los formatos del servidor.")

    @staticmethod
    def _extract_available_video_heights(info: Dict[str, Any]) -> List[int]:
        """Extrae todas las alturas de video disponibles de la información sondeada.

        Devuelve alturas estándar (1080, 720, 480, etc.) ordenadas descendente.
        """
        raw_formats = info.get("formats")
        formats: List[Dict[str, Any]] = (
            [cast(Dict[str, Any], f) for f in raw_formats if isinstance(f, dict)]
            if isinstance(raw_formats, list)
            else []
        )
        heights: set[int] = set()
        for f in formats:
            vcodec = f.get("vcodec")
            if vcodec and str(vcodec).lower() == "none":
                continue
            std_h = FormatNormalizer.infer_standard_height(f)
            if std_h > 0:
                heights.add(std_h)
        return sorted(heights, reverse=True)

    @staticmethod
    def _validate_format_availability(requested_height: int, available_heights: List[int]) -> None:
        """Verifica que la resolución solicitada existe en los formatos del servidor.

        Lanza FormatNotFoundError con las calidades disponibles si la resolución
        no se encuentra.
        """
        std_requested = FormatNormalizer.get_standard_height(requested_height)
        if std_requested not in available_heights:
            available_labels = [f"{h}p" for h in available_heights]
            raise FormatNotFoundError(
                f"La resolución solicitada ({std_requested}p) no está disponible para este video. "
                f"Calidades disponibles: {', '.join(available_labels)}"
            )

    def _build_base_opts(
        self,
        outtmpl: str,
        task_id: str,
        cancel_token: threading.Event,
        pause_token: threading.Event,
    ) -> Dict[str, Any]:
        opts: Dict[str, Any] = {
            "quiet": True,
            "no_warnings": True,
            "no_color": True,
            "noplaylist": True,
            "socket_timeout": 30,
            "windowsfilenames": True,
            "noprogress": True,
            "retries": 5,
            "fragment_retries": 5,
            "file_access_retries": 5,
            "concurrent_fragment_downloads": self.concurrent_fragments,
            "http_chunk_size": 10 * 1024 * 1024,  # 10 MB: evita estrangulamiento HTTP en YouTube
            "buffersize": 65536,
            "outtmpl": outtmpl,
            "ffmpeg_location": self.ffmpeg_adapter.get_ffmpeg_executable(),
            "progress_hooks": [self._make_progress_hook(task_id, cancel_token, pause_token)],
            "postprocessor_hooks": [self._make_postprocessor_hook(task_id, cancel_token)],
            "remote_components": ["ejs:github"],
        }
        self._apply_js_runtimes(opts)

        if self.rate_limit_bytes and self.rate_limit_bytes > 0:
            opts["ratelimit"] = self.rate_limit_bytes

        self._apply_cookie_source(opts)
        return opts

    def _make_postprocessor_hook(
        self, task_id: str, cancel: threading.Event
    ) -> Callable[[Dict[str, Any]], None]:
        def hook(d: Dict[str, Any]) -> None:
            if cancel.is_set():
                raise DownloadCancelled("Descarga cancelada por el usuario.")
            status = d.get("status")
            if status == "started":
                postprocessor_name = d.get("postprocessor") or "FFmpeg"
                logger.info(f"Postprocesador iniciado ({postprocessor_name}) para tarea {task_id}")
                if self.event_bus:
                    self.event_bus.publish(
                        DownloadProgressChangedEvent(
                            task_id=task_id,
                            progress_percent=99.0,
                            downloaded_bytes=0,
                            total_bytes=0,
                            speed_bps=0.0,
                            eta_seconds=0,
                        )
                    )

        return hook

    def _make_progress_hook(
        self, task_id: str, cancel: threading.Event, pause: threading.Event
    ) -> Callable[[Dict[str, Any]], None]:
        def hook(d: Dict[str, Any]) -> None:
            if cancel.is_set():
                raise DownloadCancelled("Descarga cancelada por el usuario.")

            while pause.is_set():
                if cancel.is_set():
                    raise DownloadCancelled("Descarga cancelada por el usuario.")
                time.sleep(0.2)

            status = d.get("status")
            if status == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                downloaded = d.get("downloaded_bytes") or 0
                speed = d.get("speed") or 0.0
                eta = d.get("eta") or 0
                if self.event_bus:
                    self.event_bus.publish(
                        DownloadProgressChangedEvent(
                            task_id=task_id,
                            progress_percent=(downloaded / total * 100.0) if total else 0.0,
                            downloaded_bytes=downloaded,
                            total_bytes=total,
                            speed_bps=speed,
                            eta_seconds=eta,
                        )
                    )

        return hook

    def _resolve_final_path(self, info: Dict[str, Any], dest_dir: str, base: str) -> Optional[str]:
        raw_requested = info.get("requested_downloads")
        requested: List[Dict[str, Any]] = (
            [cast(Dict[str, Any], r) for r in raw_requested if isinstance(r, dict)]
            if isinstance(raw_requested, list)
            else []
        )
        for req in requested:
            for key in ("filepath", "_filename", "filename"):
                filepath = req.get(key)
                if filepath and isinstance(filepath, str):
                    resolved = self._ensure_within_dest(filepath, dest_dir)
                    if resolved and os.path.exists(resolved):
                        return resolved
                    if resolved and os.path.exists(resolved.replace(".part", "")):
                        return resolved.replace(".part", "")

        for key in ("_filename", "filepath"):
            fp = info.get(key)
            if fp and isinstance(fp, str):
                resolved = self._ensure_within_dest(fp, dest_dir)
                if resolved and os.path.exists(resolved):
                    return resolved

        if os.path.isdir(dest_dir):
            candidates = [
                os.path.join(dest_dir, entry)
                for entry in os.listdir(dest_dir)
                if entry.startswith(base) and not entry.endswith(".part") and not entry.endswith(".tmp")
            ]
            candidates = [c for c in candidates if os.path.isfile(c)]
            if candidates:
                candidates.sort(key=lambda p: os.path.getsize(p), reverse=True)
                return candidates[0]
        return None

    @staticmethod
    def _ensure_within_dest(filepath: str, dest_dir: str) -> Optional[str]:
        """Verifica que un filepath retornado por yt-dlp esté dentro de dest_dir.

        Si el archivo está fuera del directorio, retorna None para que
        el caller busque en los candidatos del directorio.
        """
        abs_file = os.path.normcase(os.path.abspath(filepath))
        abs_dest = os.path.normcase(os.path.abspath(dest_dir))
        if not abs_file.startswith(abs_dest + os.sep) and abs_file != abs_dest:
            logger.warning(
                f"yt-dlp reportó archivo fuera del destino: {filepath} (destino={dest_dir})"
            )
            return None
        return filepath

    def _canonicalize_final_path(self, final_path: str, task: DownloadTask) -> str:
        dest = task.destination_path
        _, _, desired_ext = self._split_destination(dest)
        _, actual_ext = os.path.splitext(final_path)
        if actual_ext.lower() != desired_ext.lower():
            dest = os.path.splitext(dest)[0] + actual_ext

        if os.path.normcase(os.path.abspath(final_path)) == os.path.normcase(os.path.abspath(dest)):
            task.destination_path = dest
            return dest

        os.makedirs(os.path.dirname(os.path.abspath(dest)), exist_ok=True)
        for attempt in range(3):
            try:
                if os.path.exists(dest):
                    os.remove(dest)
                os.replace(final_path, dest)
                task.destination_path = dest
                return dest
            except OSError as ex:
                if attempt < 2:
                    time.sleep(0.2 * (attempt + 1))
                else:
                    logger.warning(
                        f"No se pudo renombrar de '{final_path}' a '{dest}' ({ex}); se conserva '{final_path}'."
                    )
                    task.destination_path = final_path
                    return final_path
        return final_path

    @staticmethod
    def _split_destination(destination_path: str) -> tuple[str, str, str]:
        abs_path = os.path.abspath(destination_path)
        dest_dir = os.path.dirname(abs_path)
        basename = os.path.basename(abs_path)
        base, ext = os.path.splitext(basename)
        base = YtDlpDownloadEngine._sanitize_filename(base) or "descarga"
        return dest_dir, base, ext

    @staticmethod
    def _sanitize_filename(name: str) -> str:
        """Sanitiza un nombre de archivo eliminando caracteres peligrosos.

        Remueve caracteres de control, caracteres no permitidos en nombres de archivo
        de Windows y Linux, y limita la longitud para prevenir overflow.
        """
        if not name:
            return "descarga"
        cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name)
        cleaned = cleaned.strip().rstrip(".")
        if not cleaned:
            return "descarga"
        return cleaned[:180]

    def _cleanup_task_files(self, destination_path: str) -> None:
        try:
            dest_dir, base, _ = self._split_destination(destination_path)
            if not os.path.isdir(dest_dir):
                return
            for entry in os.listdir(dest_dir):
                if entry.startswith(base) and (
                    entry.endswith((".part", ".tmp")) or re.search(r"\.f\d+\.", entry)
                ):
                    self._cleanup_file(os.path.join(dest_dir, entry))
        except Exception as ex:
            logger.warning(f"Error al limpiar archivos temporales: {ex}")

    def _cleanup_file(self, path: str) -> None:
        for attempt in range(3):
            try:
                if path and os.path.exists(path):
                    os.remove(path)
                    logger.debug(f"Archivo temporal eliminado: {path}")
                return
            except OSError as ex:
                time.sleep(0.15 * (attempt + 1))
                if attempt == 2:
                    logger.warning(f"No se pudo eliminar '{path}': {ex}")

    def _save(self, task: DownloadTask) -> None:
        if self.repository is not None:
            try:
                self.repository.save(task)
            except Exception as ex:
                logger.error(f"No se pudo persistir la tarea {task.id.value}: {ex}")
