"""Regresiones de alineación entre formato de audio, preset y extensión de archivo.

Previene el error real de FFmpeg:
  [ipod] Could not find tag for codec mp3 in stream #0, codec not currently supported in container
cuando el usuario elige M4A/WAV en Inicio pero el preset por defecto es MP3_320K,
o cuando se selecciona FLAC/OPUS sobre una ruta con otra extensión.
"""

import threading
from unittest.mock import MagicMock

from src.domain.entities.download_task import DownloadTask
from src.domain.entities.format_option import DownloadType, FormatOption
from src.domain.entities.media_metadata import MediaMetadata
from src.domain.value_objects.audio_preset import AudioPreset
from src.domain.value_objects.download_id import DownloadId
from src.domain.value_objects.media_id import MediaId
from src.domain.value_objects.url import Url
from src.infrastructure.adapters.download.ytdlp_download_engine import YtDlpDownloadEngine


def _make_fake_ydl(tmp_path):
    class FakeYDL:
        def __init__(self, opts):
            self.opts = opts

        def extract_info(self, url, download=True):
            src_path = tmp_path / "song.audio_src.webm"
            src_path.write_bytes(b"fake-audio-bytes")
            return {"_filename": str(src_path)}

        def close(self):
            pass

    return FakeYDL


def _make_ffmpeg_mock():
    ffmpeg = MagicMock()
    ffmpeg.get_ffmpeg_executable.return_value = "ffmpeg"

    def fake_convert(input_path, output_path, **kwargs):
        with open(output_path, "wb") as fh:
            fh.write(b"converted-audio")

    ffmpeg.convert_audio_with_metadata_sync.side_effect = fake_convert
    ffmpeg.probe_streams.return_value = {"audio": {"codec": "aac"}, "duration_seconds": 12.0}
    return ffmpeg


def test_m4a_format_not_overridden_by_default_mp3_preset(tmp_path):
    """Si el usuario eligió M4A (.m4a), un preset MP3_320K por defecto no debe
    enviar codec mp3 a un contenedor .m4a."""
    ffmpeg = _make_ffmpeg_mock()
    fmt = FormatOption(
        format_id="audio_140_m4a_192",
        extension="m4a",
        download_type=DownloadType.AUDIO,
        is_audio_only=True,
        target_audio_format="m4a",
        target_audio_bitrate=192,
    )
    media = MediaMetadata(
        media_id=MediaId("vid-m4a"),
        url=Url("https://www.youtube.com/watch?v=dQw4w9WgXcQ"),
        platform="YouTube",
        title="Scorpions - No One Like You",
        formats=[fmt],
    )
    dest = tmp_path / "song.m4a"
    task = DownloadTask(
        id=DownloadId("task-m4a-1"),
        media=media,
        selected_format=fmt,
        destination_path=str(dest),
        audio_preset=AudioPreset.MP3_320K,
    )

    engine = YtDlpDownloadEngine(ffmpeg_adapter=ffmpeg, ydl_factory=_make_fake_ydl(tmp_path))
    engine._do_download(task, threading.Event(), threading.Event())

    call_kwargs = ffmpeg.convert_audio_with_metadata_sync.call_args.kwargs
    assert call_kwargs["audio_format"] == "m4a"
    assert call_kwargs["bitrate_kbps"] == 192
    assert call_kwargs["output_path"].endswith(".m4a")
    assert task.destination_path.endswith(".m4a")


def test_audio_preset_aligns_mismatched_destination_extension(tmp_path):
    """Si un preset (ej. FLAC) se aplica a un formato sin target_audio_format,
    la extensión del archivo destino se alinea automáticamente a .flac."""
    ffmpeg = _make_ffmpeg_mock()
    fmt = FormatOption(
        format_id="140",
        extension="m4a",
        download_type=DownloadType.AUDIO,
        is_audio_only=True,
    )
    media = MediaMetadata(
        media_id=MediaId("vid-flac"),
        url=Url("https://www.youtube.com/watch?v=dQw4w9WgXcQ"),
        platform="YouTube",
        title="Scorpions - No One Like You",
        formats=[fmt],
    )
    dest = tmp_path / "song.m4a"
    task = DownloadTask(
        id=DownloadId("task-flac-1"),
        media=media,
        selected_format=fmt,
        destination_path=str(dest),
        audio_preset=AudioPreset.FLAC,
    )

    engine = YtDlpDownloadEngine(ffmpeg_adapter=ffmpeg, ydl_factory=_make_fake_ydl(tmp_path))
    engine._do_download(task, threading.Event(), threading.Event())

    call_kwargs = ffmpeg.convert_audio_with_metadata_sync.call_args.kwargs
    assert call_kwargs["audio_format"] == "flac"
    assert call_kwargs["output_path"].endswith(".flac")
    assert task.destination_path.endswith(".flac")


def test_unsupported_webm_audio_format_falls_back_to_mp3(tmp_path):
    """Un contenedor fuente 'webm' no soportado como salida de audio debe
    convertirse a MP3 con extensión .mp3 en lugar de romper FFmpeg."""
    ffmpeg = _make_ffmpeg_mock()
    fmt = FormatOption(
        format_id="audio_251_webm_160",
        extension="webm",
        download_type=DownloadType.AUDIO,
        is_audio_only=True,
        target_audio_format="webm",
        target_audio_bitrate=160,
    )
    media = MediaMetadata(
        media_id=MediaId("vid-webm"),
        url=Url("https://www.youtube.com/watch?v=dQw4w9WgXcQ"),
        platform="YouTube",
        title="Rock Track",
        formats=[fmt],
    )
    dest = tmp_path / "song.webm"
    task = DownloadTask(
        id=DownloadId("task-webm-1"),
        media=media,
        selected_format=fmt,
        destination_path=str(dest),
    )

    engine = YtDlpDownloadEngine(ffmpeg_adapter=ffmpeg, ydl_factory=_make_fake_ydl(tmp_path))
    engine._do_download(task, threading.Event(), threading.Event())

    call_kwargs = ffmpeg.convert_audio_with_metadata_sync.call_args.kwargs
    assert call_kwargs["audio_format"] == "mp3"
    assert call_kwargs["output_path"].endswith(".mp3")
    assert task.destination_path.endswith(".mp3")


def test_inicio_audio_row_dispatch_uses_mp3_instead_of_raw_webm(tmp_path):
    """Pulsar 'Descargar' en una fila de audio (pestaña Audio o Recomendado)
    debe descargar MP3 cuando MP3 está seleccionado, nunca .webm."""
    from PySide6.QtWidgets import QApplication
    from src.domain.entities.format_option import AudioFormat, VideoQualityOption
    from src.presentation.views.inicio_view import InicioView

    app = QApplication.instance() or QApplication([])
    assert app is not None

    media = MediaMetadata(
        media_id=MediaId("vid-ui-mp3"),
        url=Url("https://www.youtube.com/watch?v=dQw4w9WgXcQ"),
        platform="YouTube",
        title="Scorpions - No One Like You",
        video_quality_options=[
            VideoQualityOption(
                height=1080,
                label="1080p",
                badge="HD",
                video_format_id="137",
                audio_format_id="251",
                needs_ffmpeg_merge=True,
                is_best_quality=True,
            )
        ],
        audio_formats=[
            AudioFormat(format_id="251", extension="webm", bitrate_kbps=160.0, audio_codec="opus"),
        ],
    )

    view = InicioView()
    view.set_metadata(media)
    view.txt_dest.setText(str(tmp_path))

    captured = {}
    view.download_requested.connect(lambda m, f, d: captured.update(fmt=f, dest=d))

    # 1. En pestaña Audio (MP3 seleccionado por defecto): la fila muestra MP3 y descarga .mp3
    view.btn_format_audio.setChecked(True)
    assert len(view._audio_rows) == 1
    assert view._audio_rows[0].lbl_format.text() == "MP3"
    view._dispatch_row_download(view._audio_rows[0])
    assert captured["fmt"] == "audio_251_mp3_320"
    assert captured["dest"].endswith(".mp3")

    # 2. En pestaña Recomendado: la fila de audio muestra MP3 y seleccionarla descarga .mp3
    captured.clear()
    view.btn_format_recommended.setChecked(True)
    assert len(view._audio_rows) == 1
    assert view._audio_rows[0].lbl_format.text() == "MP3"
    view._audio_rows[0].radio.setChecked(True)
    view._on_download_clicked()
    assert captured["fmt"] == "audio_251_mp3_320"
    assert captured["dest"].endswith(".mp3")
