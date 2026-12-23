import logging
import os
import re
import shutil
import subprocess
import threading
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

_EXPECTED_FFMPEG_NAMES = ("ffmpeg", "ffmpeg.exe")
_IMAGEIO_FFMPEG_RE = re.compile(r"^ffmpeg-[a-z0-9._-]+(\.exe)?$", re.IGNORECASE)


class CancelledOperationError(RuntimeError):
    """Se eleva cuando una operación FFmpeg es abortada por cancelación del usuario."""


class FFmpegProcessAdapter:
    """Adaptador de infraestructura que gestiona la detección y ejecución de FFmpeg como proceso Sidecar."""

    def __init__(self, custom_binary_path: Optional[str] = None) -> None:
        self.custom_binary_path = custom_binary_path
        self._cached_executable: Optional[str] = None
        self._cached_version: Optional[str] = None

    def get_ffmpeg_executable(self) -> str:
        """Determina la ruta del ejecutable FFmpeg (embebido local, binario pip o PATH del sistema).

        Valida que el ejecutable sea un nombre esperado para prevenir ejecución de binarios arbitrarios.
        """
        if self._cached_executable:
            return self._cached_executable

        candidates: List[str] = []
        if self.custom_binary_path:
            if self._is_safe_binary(self.custom_binary_path):
                candidates.append(self.custom_binary_path)
            else:
                logger.warning(f"Binario personalizado rechazado (nombre inesperado): {self.custom_binary_path}")

        import sys
        if getattr(sys, "frozen", False):
            app_dir = os.path.dirname(sys.executable)
            candidates.append(os.path.join(app_dir, "ffmpeg.exe"))
            candidates.append(os.path.join(app_dir, "ffmpeg"))
            internal_dir = os.path.join(app_dir, "_internal")
            candidates.append(os.path.join(internal_dir, "ffmpeg.exe"))
            candidates.append(os.path.join(internal_dir, "ffmpeg"))

        candidates.append(os.path.join(os.getcwd(), "bin", "ffmpeg.exe"))
        candidates.append(os.path.join(os.getcwd(), "bin", "ffmpeg"))

        for candidate in candidates:
            if candidate and os.path.exists(candidate) and self._is_safe_binary(candidate):
                self._cached_executable = candidate
                return candidate

        system_ffmpeg = shutil.which("ffmpeg")
        if system_ffmpeg and self._is_safe_binary(system_ffmpeg):
            self._cached_executable = system_ffmpeg
            return system_ffmpeg

        try:
            import imageio_ffmpeg
            bundled = str(imageio_ffmpeg.get_ffmpeg_exe())
            if bundled and os.path.exists(bundled) and self._is_safe_binary(bundled):
                self._cached_executable = bundled
                return bundled
        except ImportError:
            logger.debug("imageio-ffmpeg no está instalado; se usará el comando 'ffmpeg' del sistema.")

        return "ffmpeg"

    @staticmethod
    def _is_safe_binary(path: str) -> bool:
        """Verifica que un binario tenga un nombre esperado (ffmpeg, ffmpeg.exe o binario de imageio-ffmpeg)."""
        basename = os.path.basename(path).lower()
        return basename in _EXPECTED_FFMPEG_NAMES or bool(_IMAGEIO_FFMPEG_RE.match(basename))

    def get_ffmpeg_version(self) -> str:
        """Retorna la versión de FFmpeg detectada o un mensaje de no disponible."""
        if self._cached_version:
            return self._cached_version

        exe = self.get_ffmpeg_executable()
        try:
            res = subprocess.run(
                [exe, "-version"],
                capture_output=True,
                timeout=10,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
            )
            if res.returncode == 0:
                first_line = res.stdout.decode("utf-8", errors="replace").splitlines()
                self._cached_version = first_line[0].strip() if first_line else "FFmpeg (sin versión)"
                return self._cached_version
        except Exception as ex:
            logger.warning(f"No se pudo obtener la versión de FFmpeg: {ex}")

        return "No disponible"

    def check_ffmpeg_sync(self) -> Tuple[bool, str]:
        """Verifica disponibilidad, ruta y versión de FFmpeg de forma síncrona (hilo secundario)."""
        exe = self.get_ffmpeg_executable()
        version = self.get_ffmpeg_version()
        available = not version.startswith("No disponible")
        return available, f"{exe} — {version}"

    def check_availability_sync(self) -> Tuple[bool, str]:
        """Verifica de forma síncrona si FFmpeg está disponible, retornando (disponible, versión)."""
        return self.check_ffmpeg_sync()

    # ------------------------------------------------------------------ Sincrónico (hilos del motor)

    def probe_streams(self, file_path: str) -> Dict[str, Any]:
        """Inspecciona un archivo multimedia con `ffmpeg -i` y extrae codecs, resolución y duración.

        Retorna un dict con las claves: format_name, duration_seconds, video, audio.
        video/audio: dict con codec, width, height, fps (solo aplicables a video).
        """
        exe = self.get_ffmpeg_executable()
        try:
            res = subprocess.run(
                [exe, "-hide_banner", "-i", file_path],
                capture_output=True,
                timeout=60,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
            )
        except Exception as ex:
            logger.warning(f"No se pudo inspeccionar '{file_path}': {ex}")
            return {"format_name": "", "duration_seconds": None, "video": {}, "audio": {}, "error": str(ex)}

        text = (res.stderr or b"").decode("utf-8", errors="replace")
        return self.parse_probe_output(text)

    @staticmethod
    def parse_probe_output(text: str) -> Dict[str, Any]:
        """Parsea la salida de `ffmpeg -i` (stderr) extrayendo contenedor, duración, video y audio."""
        # Unir líneas envueltas por ffmpeg (la resolución puede quedar en una línea continuada)
        joined: List[str] = []
        for raw in text.splitlines():
            line = raw.strip()
            if line.startswith(("Stream #", "Duration:", "Input #")):
                joined.append(line)
            elif joined:
                joined[-1] += " " + line

        result: Dict[str, Any] = {
            "format_name": "",
            "duration_seconds": None,
            "video": {},
            "audio": {},
        }

        for line in joined:
            if line.startswith("Input #"):
                m = re.search(r"Input #\d+, (.+?), from ", line)
                if m:
                    result["format_name"] = m.group(1).strip()
            elif line.startswith("Duration:"):
                m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", line)
                if m:
                    h, mm, ss = m.groups()
                    result["duration_seconds"] = int(h) * 3600 + int(mm) * 60 + float(ss)
            elif "Video:" in line and not result["video"]:
                vm = re.search(r"Video:\s*(\S+)", line)
                rm = re.search(r"(\d{3,5})x(\d{3,5})", line)
                fm = re.search(r",\s*([\d.]+)\s*(?:fps|tb)", line)
                result["video"] = {
                    "codec": vm.group(1) if vm else "",
                    "width": int(rm.group(1)) if rm else None,
                    "height": int(rm.group(2)) if rm else None,
                    "fps": float(fm.group(1)) if fm else None,
                }
            elif "Audio:" in line and not result["audio"]:
                am = re.search(r"Audio:\s*([^,\s]+)", line)
                sm = re.search(r"(\d+)\s*Hz", line)
                result["audio"] = {
                    "codec": am.group(1) if am else "",
                    "sample_rate": int(sm.group(1)) if sm else None,
                }

        if not result["video"] and not result["audio"] and not result["format_name"]:
            result["error"] = "Archivo no legible o no es multimedia."

        return result

    def extract_audio_sync(
        self,
        input_path: str,
        output_path: str,
        audio_format: str = "mp3",
        bitrate_kbps: int = 320,
        cancel_event: Optional[threading.Event] = None,
    ) -> None:
        """Extrae/transcodifica audio con FFmpeg en modo síncrono, matable mediante cancel_event.

        - mp3:  libmp3lame con -b:a <bitrate>k
        - m4a:  aac con -b:a <bitrate>k
        - wav:  pcm_s16le (sin compresión; se ignora bitrate)
        """
        exe = self.get_ffmpeg_executable()
        codec_args = ["-vn"]
        fmt = audio_format.lower()

        if fmt == "mp3":
            codec_args.extend(["-c:a", "libmp3lame", "-b:a", f"{bitrate_kbps}k", "-compression_level", "5"])
        elif fmt == "m4a":
            codec_args.extend(["-c:a", "aac", "-b:a", f"{bitrate_kbps}k"])
        elif fmt == "flac":
            codec_args.extend(["-c:a", "flac"])
        elif fmt == "wav":
            codec_args.extend(["-c:a", "pcm_s16le"])
        elif fmt == "opus":
            codec_args.extend(["-c:a", "libopus", "-b:a", f"{bitrate_kbps}k"])
        else:
            raise ValueError(f"Formato de audio no soportado: {audio_format}")

        cmd = [exe, "-y", "-hide_banner", "-loglevel", "error", "-i", input_path] + codec_args + [output_path]

        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=flags,
        )

        if cancel_event is not None:
            while proc.poll() is None:
                if cancel_event.is_set():
                    try:
                        proc.kill()
                    except Exception:
                        pass
                    raise CancelledOperationError("Extracción de audio cancelada por el usuario.")
                cancel_event.wait(0.05)

        _, stderr = proc.communicate()
        if proc.returncode != 0:
            err_msg = stderr.decode("utf-8", errors="replace")[-1500:]
            raise RuntimeError(f"Error al extraer audio {fmt} con FFmpeg: {err_msg}")

        if not os.path.exists(output_path) or os.path.getsize(output_path) <= 0:
            raise RuntimeError(f"La extracción de audio no produjo un archivo válido: {output_path}")

    def convert_audio_with_metadata_sync(
        self,
        input_path: str,
        output_path: str,
        audio_format: str = "mp3",
        bitrate_kbps: Optional[int] = 320,
        thumbnail_path: Optional[str] = None,
        title: Optional[str] = None,
        artist: Optional[str] = None,
        album: Optional[str] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> None:
        """Transcodifica audio profesionalmente incrustando metadatos ID3 y carátula de álbum."""
        exe = self.get_ffmpeg_executable()
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        fmt = audio_format.lower()

        cmd = [exe, "-y", "-hide_banner", "-loglevel", "error", "-i", input_path]
        has_thumbnail = bool(thumbnail_path and os.path.exists(thumbnail_path) and os.path.getsize(thumbnail_path) > 0)

        if has_thumbnail and thumbnail_path:
            cmd.extend(["-i", thumbnail_path])

        if has_thumbnail and fmt in ("mp3", "m4a", "flac"):
            cmd.extend(["-map", "0:a", "-map", "1:v"])
            thumb_is_jpeg = bool(thumbnail_path and thumbnail_path.lower().endswith((".jpg", ".jpeg")))
            vcodec_thumb = "copy" if thumb_is_jpeg else "mjpeg"
            if fmt == "mp3":
                cmd.extend(["-c:v", vcodec_thumb, "-id3v2_version", "3", "-metadata:s:v", "title=Album cover", "-metadata:s:v", "comment=Cover (front)"])
            elif fmt in ("m4a", "flac"):
                cmd.extend(["-c:v", vcodec_thumb, "-disposition:v", "attached_pic"])
        else:
            cmd.extend(["-map", "0:a?", "-vn"])

        if fmt == "mp3":
            cmd.extend(["-c:a", "libmp3lame", "-compression_level", "5"])
            if bitrate_kbps:
                cmd.extend(["-b:a", f"{bitrate_kbps}k"])
        elif fmt == "m4a":
            cmd.extend(["-c:a", "aac"])
            if bitrate_kbps:
                cmd.extend(["-b:a", f"{bitrate_kbps}k"])
        elif fmt == "flac":
            cmd.extend(["-c:a", "flac"])
        elif fmt == "wav":
            cmd.extend(["-c:a", "pcm_s16le"])
        elif fmt == "opus":
            cmd.extend(["-c:a", "libopus"])
            if bitrate_kbps:
                cmd.extend(["-b:a", f"{bitrate_kbps}k"])
        else:
            cmd.extend(["-c:a", "libmp3lame", "-b:a", "320k"])

        if title:
            cmd.extend(["-metadata", f"title={title}"])
        if artist:
            cmd.extend(["-metadata", f"artist={artist}"])
        if album:
            cmd.extend(["-metadata", f"album={album}"])

        cmd.append(output_path)

        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=flags)
        if cancel_event is not None:
            while proc.poll() is None:
                if cancel_event.is_set():
                    try:
                        proc.kill()
                    except Exception:
                        pass
                    raise CancelledOperationError("Conversión de audio cancelada por el usuario.")
                cancel_event.wait(0.05)

        _, stderr = proc.communicate()
        if proc.returncode != 0:
            err_msg = stderr.decode("utf-8", errors="replace")[-1500:]
            if has_thumbnail:
                logger.warning(f"Incrustación de carátula falló ({err_msg}). Reintentando sin carátula...")
                return self.convert_audio_with_metadata_sync(
                    input_path=input_path,
                    output_path=output_path,
                    audio_format=fmt,
                    bitrate_kbps=bitrate_kbps,
                    thumbnail_path=None,
                    title=title,
                    artist=artist,
                    album=album,
                    cancel_event=cancel_event,
                )
            raise RuntimeError(f"Error al procesar audio {fmt} con FFmpeg: {err_msg}")

        if not os.path.exists(output_path) or os.path.getsize(output_path) <= 0:
            raise RuntimeError(f"La conversión de audio no produjo un archivo válido: {output_path}")
