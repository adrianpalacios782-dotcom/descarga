import threading
from src.infrastructure.adapters.download.ytdlp_download_engine import YtDlpDownloadEngine
from src.infrastructure.adapters.platforms.base_platform_adapter import BasePlatformAdapter
from src.infrastructure.adapters.platforms.generic_adapter import GenericAdapter
from src.infrastructure.adapters.platforms.platform_registry import PlatformRegistry


def test_download_engine_cookies_opts_injection():
    engine = YtDlpDownloadEngine(cookies_from_browser="chrome")
    assert engine.cookies_from_browser == "chrome"

    cancel = threading.Event()
    pause = threading.Event()
    opts = engine._build_base_opts("out.mp4", "task-1", cancel, pause)
    assert opts.get("cookiesfrombrowser") == ("chrome",)

    # Cambiar navegador dinámicamente
    engine.set_cookies_from_browser("firefox")
    assert engine.cookies_from_browser == "firefox"
    opts2 = engine._build_base_opts("out.mp4", "task-1", cancel, pause)
    assert opts2.get("cookiesfrombrowser") == ("firefox",)

    # Desactivar
    engine.set_cookies_from_browser("")
    assert engine.cookies_from_browser is None
    opts3 = engine._build_base_opts("out.mp4", "task-1", cancel, pause)
    assert "cookiesfrombrowser" not in opts3


def test_base_platform_adapter_cookies_opts():
    adapter = GenericAdapter(cookies_from_browser="edge")
    opts = adapter._build_ydl_opts()
    assert opts.get("cookiesfrombrowser") == ("edge",)

    adapter.cookies_from_browser = None
    opts2 = adapter._build_ydl_opts()
    assert "cookiesfrombrowser" not in opts2


def test_platform_registry_propagates_cookies():
    registry = PlatformRegistry(cookies_from_browser="brave")
    for adapter in registry._adapters:
        if isinstance(adapter, BasePlatformAdapter):
            assert adapter.cookies_from_browser == "brave"

    registry.set_cookies_from_browser("chrome")
    for adapter in registry._adapters:
        if isinstance(adapter, BasePlatformAdapter):
            assert adapter.cookies_from_browser == "chrome"

    registry.set_cookies_from_browser(None)
    for adapter in registry._adapters:
        if isinstance(adapter, BasePlatformAdapter):
            assert adapter.cookies_from_browser is None


def test_cookie_file_injection(tmp_path):
    cookie_file = tmp_path / "test_cookies.txt"
    cookie_file.write_text("# Netscape HTTP Cookie File\n")

    # Engine
    engine = YtDlpDownloadEngine(cookiefile=str(cookie_file))
    assert engine.cookiefile == str(cookie_file)
    opts = engine._build_base_opts("out.mp4", "task-1", threading.Event(), threading.Event())
    assert opts.get("cookiefile") == str(cookie_file)

    # Dinámico
    engine.set_cookie_file(None)
    assert engine.cookiefile is None

    # Adapter
    adapter = GenericAdapter(cookiefile=str(cookie_file))
    opts2 = adapter._build_ydl_opts()
    assert opts2.get("cookiefile") == str(cookie_file)

    # Registry
    registry = PlatformRegistry(cookiefile=str(cookie_file))
    for a in registry._adapters:
        if isinstance(a, BasePlatformAdapter):
            assert a.cookiefile == str(cookie_file)


def test_audio_download_retries_without_browser_cookies_on_lock_error(tmp_path):
    from unittest.mock import MagicMock
    from src.domain.entities.download_task import DownloadTask
    from src.domain.entities.format_option import DownloadType, FormatOption
    from src.domain.entities.media_metadata import MediaMetadata
    from src.domain.value_objects.download_id import DownloadId
    from src.domain.value_objects.media_id import MediaId
    from src.domain.value_objects.url import Url

    seen_opts = []

    class FakeYDL:
        def __init__(self, opts):
            self.opts = opts
            seen_opts.append(dict(opts))

        def extract_info(self, url, download=True):
            if "cookiesfrombrowser" in self.opts:
                raise RuntimeError("Could not copy Chrome cookie database")
            src_path = tmp_path / "song.audio_src.webm"
            src_path.write_bytes(b"fake-audio-bytes")
            return {"_filename": str(src_path)}

        def close(self):
            pass

    ffmpeg = MagicMock()
    ffmpeg.get_ffmpeg_executable.return_value = "ffmpeg"

    def fake_convert(input_path, output_path, **kwargs):
        with open(output_path, "wb") as fh:
            fh.write(b"fake-mp3-data")

    ffmpeg.convert_audio_with_metadata_sync.side_effect = fake_convert
    ffmpeg.probe_streams.return_value = {"audio": {"codec": "mp3"}, "duration_seconds": 10.0}

    fmt = FormatOption(
        format_id="audio_best",
        extension="mp3",
        download_type=DownloadType.AUDIO,
        is_audio_only=True,
        target_audio_format="mp3",
        target_audio_bitrate=192,
    )
    media = MediaMetadata(
        media_id=MediaId("vid1"),
        url=Url("https://www.youtube.com/watch?v=dQw4w9WgXcQ"),
        platform="YouTube",
        title="Song",
        formats=[fmt],
    )
    dest = tmp_path / "song.mp3"
    task = DownloadTask(
        id=DownloadId("task-audio-1"),
        media=media,
        selected_format=fmt,
        destination_path=str(dest),
    )

    engine = YtDlpDownloadEngine(
        ffmpeg_adapter=ffmpeg,
        ydl_factory=FakeYDL,
        cookies_from_browser="chrome",
    )
    engine._do_download(task, threading.Event(), threading.Event())

    assert len(seen_opts) == 2
    assert seen_opts[0].get("cookiesfrombrowser") == ("chrome",)
    assert "cookiesfrombrowser" not in seen_opts[1]
    assert dest.exists() and dest.stat().st_size > 0
