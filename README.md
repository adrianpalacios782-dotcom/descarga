# osvaldoDownloaderPro

<div align="center">

![osvaldoDownloaderPro Banner](assets/icon_256.png)

### Gestor Profesional y Universal de Descargas Multimedia para Windows

[![Version](https://img.shields.io/badge/version-1.5.8-blue.svg?style=flat-square)](https://github.com/adrianpalacios782-dotcom/descarga/releases/tag/v1.5.8)
[![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-blue.svg?style=flat-square)](https://www.python.org/)
[![GUI](https://img.shields.io/badge/Qt6-PySide6-41CD52.svg?style=flat-square)](https://pyside.org/)
[![Architecture](https://img.shields.io/badge/Clean%20Architecture-Hexagonal%20%2B%20DDD-orange.svg?style=flat-square)]()
[![Type Checking](https://img.shields.io/badge/mypy-strict%20100%25-brightgreen.svg?style=flat-square)]()
[![Tests](https://img.shields.io/badge/tests-820%20passed%20(100%25)-brightgreen.svg?style=flat-square)]()
[![License](https://img.shields.io/badge/license-MIT-green.svg?style=flat-square)](LICENSE)

*Aplicación de escritorio nativa, moderna e independiente diseñada para el análisis, descarga acelerada, recorte de segmentos, conversión y organización de contenido multimedia desde más de 15 plataformas web y cualquier sitio público con vídeo o audio.*
[ Descargar v1.5.8](#-descargar-para-windows) • [ Novedades v1.5.8](#-novedades-en-la-versión-158) • [ Plataformas](#-plataformas-soportadas) • [ Características](#-características-principales) • [ Calidades](#-desbloquear-todas-las-calidades-720p-1080p-4k-60-fps) • [ Seguridad](#-seguridad-y-resiliencia) • [ Desarrollo](#-desarrollo-y-pruebas)

</div>

---

##  Descargar para Windows

###  [Descargar osvaldoDownloaderPro v1.5.8 (Instalador Oficial)](https://github.com/adrianpalacios782-dotcom/descarga/releases/download/v1.5.8/osvaldoDownloaderPro-1.5.8-Setup.exe)

En la sección **Assets** de la [release oficial v1.5.8](https://github.com/adrianpalacios782-dotcom/descarga/releases/tag/v1.5.8) encontrarás:

> - **`osvaldoDownloaderPro-1.5.8-Setup.exe`** (~181 MB) — Instalador oficial para Windows.
> - **`osvaldoDownloaderPro-1.5.8-portable.zip`** (~256 MB) — Versión portable sin instalación.
>
> *Incluyen el ejecutable completo, motor `yt-dlp` + solver local `yt_dlp_ejs`, runtime JS embebido (`deno.exe`), FFmpeg nativo y todas las dependencias.*

```
Sumas de verificación criptográficas (SHA-256):
Consulte SHA256SUMS.txt en la página de releases para verificar la integridad del paquete.
```

###  Instalación Rápida
1. Descarga **`osvaldoDownloaderPro-1.5.8-Setup.exe`** desde [GitHub Releases v1.5.8](https://github.com/adrianpalacios782-dotcom/descarga/releases/tag/v1.5.8).
2. Ejecuta el archivo instalador (no requiere privilegios de administrador para la instalación por usuario).
3. Sigue el asistente de instalación y abre **osvaldoDownloaderPro** desde el Menú Inicio o acceso directo de escritorio.

###  Requisitos del Sistema
- **Sistema Operativo:** Windows 10 x64 (versión 1809+) o Windows 11 x64.
- **Arquitectura:** x86_64 (64 bits).
- **Sin requisitos adicionales:**
  - ✅ **No requiere Python ni Node.js instalados** (`deno.exe` y `yt_dlp_ejs` incluidos).
  - ✅ **No requiere instalar FFmpeg por separado** (incluido y verificado automáticamente).
  - ✅ **No requiere .NET Runtime externo.**

> [!NOTE]
> **Aviso de Windows SmartScreen:** Al ser una versión de código abierto sin certificado de firma digital comercial de pago, Windows puede mostrar la ventana *"Windows protegió su PC"*. Para continuar, pulse en **Más información** y luego en **Ejecutar de todas formas**.

---

##  Novedades en la Versión 1.5.8

- **Descargas de música / MP3 mucho más rápidas:** estrategia rápida `android_vr` en 1 petición para audio, `http_chunk_size` anti-estrangulamiento en YouTube, caché de runtimes JS (`deno`/`node`), descarga de carátula en paralelo y conversión FFmpeg optimizada sin `probe_streams` redundante.

##  Novedades en la Versión 1.5.7

- **Descarga directa en MP3 (1 clic):** pestaña **`♪ Audio (MP3)`** y fila **`MP3 · 320 kbps`** en **Recomendado** y **Audio**; el botón **Descargar** de cada fila respeta el formato elegido (`MP3`, `M4A`, `WAV`, `FLAC`, `OPUS`) y evita errores de contenedor con pistas fuente `.webm`.

##  Novedades en la Versión 1.5.6

- **Corrección de audio M4A / WAV / FLAC / OPUS en FFmpeg:** resuelto el error de contenedor (`Could not find tag for codec mp3 in stream #0`) al elegir M4A/WAV mientras el preset profesional estaba en MP3. Ahora ambos selectores se sincronizan automáticamente y el motor garantiza la correspondencia entre códec y extensión final.
- **Estabilidad UI y tipado 100% limpio:** eliminada la conexión duplicada de descargas en lote, 0 errores en `pyright`, `mypy --strict` y `ruff`, y **818 pruebas automatizadas** en verde.

##  Novedades en la Versión 1.5.5

- **Solución definitiva para YouTube (video y MP3) en equipos de clientes:** el instalador y el ZIP portable ahora incluyen **`deno.exe`** (runtime JS embebido) y **`yt_dlp_ejs`** (solver local), además del cliente **`android_vr`** en el fallback nativo para evitar el error *"solo recursos auxiliares"* en equipos sin Node.js.
- **Recuperación automática ante cookies bloqueadas en descargas:** si Chrome o Edge están abiertos y Windows bloquea su base de cookies durante la descarga de video, MP3 o análisis de playlists, la app reintenta automáticamente sin cookies del navegador en lugar de fallar.
- **Audio MP3 / FLAC / OPUS corregido:** arreglada la descarga en lote en modo *"Solo Audio (MP3)"* (ahora genera `.mp3` con `AudioPreset.MP3_320K`), soporte de `flac`/`opus` en `extract_audio_sync`, preservación de metadatos ID3 si falla la carátula y aceptación del binario fallback de `imageio-ffmpeg`.
- **Vinculación automática de sesión y Capa 1/Capa 2 de YouTube:** detección de perfil activo de Chrome/Brave/Edge/Firefox con indicador de estado de sesión en la UI y fallback nativo multi-cliente (`web_embedded`, `ios`, `android_vr`, `android`, `web`).
- **Calidad y limpieza:** `ruff` y `mypy --strict` con 0 errores en 113 módulos fuente, **816 pruebas automatizadas** en verde y eliminación de código muerto.

<details>
<summary><b> Ver Novedades Anteriores (v1.4.0 – v1.5.4)</b></summary>

### Versión 1.5.4
- Publicación automatizada en GitHub Actions (`ci.yml` y `release.yml`), clientes `ios`/`tv_simply`, PO Token/Visitor Data operativos y documentación de firma (`docs/SIGNING.md`).

### Versión 1.5.3
- Botón rápido de `cookies.txt`, aviso de bloqueo del navegador en Windows, cookies en TikTok y corrección del tema claro.

### Versión 1.5.2
- Integración de solver JavaScript EJS (`yt-dlp-ejs`), inyección automática de FFmpeg y guía `docs/COOKIES.md`.

### Versión 1.5.1
- Cierre ordenado de la cola de descargas (`DownloadQueueManager.shutdown`), liberación limpia de hilos de miniaturas y suite de pruebas hermética.

### Versión 1.5.0
- Detección automática de navegadores, `ErrorClassifierService`, `extract_clean_url` y hooks de estado de postprocesamiento.

### Versión 1.4.0
- Recorte de tiempo en vivo (Lossless Time-Clipper), soporte de 15+ plataformas, sincronización de temas (Oscuro/OLED/Claro), fragmentos concurrentes DASH/HLS, Drag & Drop global y actualizador dinámico de `yt-dlp`.

</details>

---

##  Plataformas Soportadas

| Plataforma | Soporte de Video | Audio / MP3 | Subtítulos | Resoluciones Máximas |
|:---|:---:|:---:|:---:|:---:|
| **YouTube** (Videos, Shorts, Playlists) | ✅ | ✅ | ✅ | Hasta 4K / 8K / 60 FPS |
| **TikTok** (Sin marca de agua) | ✅ | ✅ | — | HD Original |
| **Instagram** (Reels, Posts, Videos) | ✅ | ✅ | — | HD Original |
| **Facebook** (Videos públicos, Watch) | ✅ | ✅ | — | Hasta 1080p |
| **Twitch** (Clips y VODs completos) | ✅ | ✅ | — | Hasta 1080p60 |
| **Kick** (Clips y transmisiones grabadas) | ✅ | ✅ | — | Hasta 1080p60 |
| **Twitter / X** (Videos y GIFs) | ✅ | ✅ | — | HD Original |
| **Reddit** (Videos con audio multiplexado) | ✅ | ✅ | — | HD Original |
| **Vimeo** (Videos públicos y protegidos) | ✅ | ✅ | ✅ | Hasta 4K |
| **SoundCloud** (Pistas de audio directo) | — | ✅ | — | 320 kbps MP3/FLAC |
| **Pinterest** (Pines de video) | ✅ | ✅ | — | HD Original |
| **Dailymotion** | ✅ | ✅ | ✅ | Hasta 1080p |
| **Bilibili** | ✅ | ✅ | ✅ | Hasta 1080p / 4K |
| **Bluesky & Threads** | ✅ | ✅ | — | HD Original |
| **Modo Genérico Seguro (Cualquier Web)** | ✅ | ✅ | ✅ | Calidad máxima del host |

---

##  Características Principales

###  1. Pantalla de Inicio y Análisis Inteligente
- **Caja de URL Multifunción:** Pega URLs, detecta automáticamente enlaces válidos del portapapeles o arrastra enlaces directamente (`Drag & Drop`).
- **Tarjeta de Previsualización (`ContentPreviewCard`):** Miniatura 16:9 de alta resolución, badge de duración, etiquetas de plataforma, selector de pistas de audio y sinopsis expandible.
- **Tabla Estructurada de Formatos:** Lista interactiva con resolución, códec (H.264, VP9, AV1), tasa de cuadros (FPS), estimación de peso en MB/GB y badge de calidad recomendada.
- **Configuración de Salida Inmediata:** Modifica el nombre del archivo y la carpeta de destino en un clic antes de iniciar la descarga.

###  2. Extracción y Conversión de Audio de Alta Fidelidad
- Conversión automática a **MP3**, **M4A** o **WAV**.
- Tasa de bits personalizable (128 kbps, 192 kbps, 256 kbps, 320 kbps).
- Preservación de metadatos ID3 y carátula incrustada vía FFmpeg.

###  3. Subtítulos y Accesibilidad (CC)
- Detección en tiempo real de subtítulos manuales y pistas generadas automáticamente.
- Opciones de descarga: incrustación directa en el contenedor `.mp4`/`.mkv` o descarga en archivos independientes `.srt` y `.vtt`.

###  4. Descargas Masivas por Lotes (Batch Downloads)
- Modal multilínea para ingresar decenas de enlaces simultáneos o importar archivos `.txt`.
- Configuración global de calidad y carpeta unificada para descargas en serie o concurrentes.

###  5. Biblioteca Local: Historial y Favoritos
- **Historial Completo:** Registro detallado con estado, velocidad media, fecha y peso final.
- **Menú Contextual Integrado:** Clic derecho para reproducir el archivo con el reproductor predeterminado, abrir la carpeta en el Explorador de Windows, copiar URL o eliminar.
- **Colección de Favoritos (`FavoritosView`):** Guarda enlaces con un clic (`♡ Guardar`) para redescargarlos en cualquier momento.
- **Base de Datos Robusta:** SQLite con modo WAL (Write-Ahead Logging) para máxima concurrencia y cero corrupción.

###  6. Configuración Avanzada y Gestión de Sesiones
- **Límite de Velocidad:** Control de ancho de banda (500 KB/s hasta 50 MB/s o sin límite).
- **Concurrencia Configurable:** Ajuste de descargas simultáneas (1 a 10) y fragmentos DASH (1 a 8).
- **Soporte de Cookies (Navegador o cookies.txt):** Conexión segura con Chrome, Edge, Firefox o Brave, o mediante un archivo `cookies.txt`, para descargar contenido privado o con restricción de edad y desbloquear todas las calidades (ver [guía de desbloqueo de calidades](docs/COOKIES.md)).
- **Integración con System Tray:** Minimizar a la bandeja del sistema con notificaciones nativas de Windows al completar descargas.

---

##  Desbloquear Todas las Calidades (720p, 1080p, 4K, 60 FPS)

Para los videos donde YouTube exige verificar que eres un usuario real (o aplican restricción de edad), indícale tus cookies de sesión y YouTube entregará de inmediato todas las resoluciones: 1080p, 1440p, 4K, 8K y 60 FPS.

**Método recomendado: archivo cookies.txt (más rápido y sin conflictos)**

1. Instala en tu navegador habitual (Chrome, Firefox, Edge o Brave) una extensión para exportar cookies en formato Netscape, por ejemplo: **Get cookies.txt LOCALLY** (código abierto y segura).
2. Entra a [YouTube](https://www.youtube.com) con tu cuenta y haz clic en el icono de la extensión para descargar tu archivo `cookies.txt`.
3. Abre **osvaldoDownloaderPro**, ve a la pestaña **Configuración** y, en la sección **AVANZADO (SESIÓN Y CONTENIDO RESTRINGIDO)**, haz clic en **Examinar...** junto a *"Archivo de cookies (cookies.txt)"* y selecciona tu archivo.
4. Haz clic en **Guardar Preferencias**.
5. Regresa a la pestaña **Inicio** y vuelve a pegar el enlace del video: YouTube entregará de inmediato todas las resoluciones (1080p, 1440p, 4K, 60 FPS).

> [!NOTE]
> Si en lugar de un archivo `cookies.txt` prefieres seleccionar directamente Google Chrome (u otro navegador) en el desplegable *"Navegador para cookies"*, asegúrate de cerrarlo por completo antes de analizar o descargar, ya que Windows bloquea la base de datos de cookies de Chrome mientras el navegador está abierto en segundo plano.

 Guía completa paso a paso, método alternativo, privacidad y solución de problemas: **[docs/COOKIES.md](docs/COOKIES.md)**.

---

##  Seguridad y Resiliencia

osvaldoDownloaderPro implementa estándares estrictos de seguridad comprobados por pruebas unitarias automatizadas:

- **Protección Anti-SSRF (Server-Side Request Forgery):** Bloqueo total de `localhost`, IPs privadas (RFC 1918: `10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`), direcciones link-local (`169.254.0.0/16`), multicast, loopback IPv6 (`::1`), y dominios internos reservados RFC 6761/8375 (`.local`, `.lan`, `.internal`, `.corp`).
- **Anti-Path Traversal:** Sanitización estricta de nombres de archivo y confinamiento en el directorio de destino para evitar escrituras fuera de ruta (`../`).
- **Nombres Reservados de Windows:** Neutralización de nombres de dispositivo inválidos en NTFS/FAT32 (`CON`, `PRN`, `AUX`, `NUL`, `COM1-9`, `LPT1-9`) y caracteres prohibidos (`<>:"/\|?*`).
- **Redacción de Credenciales en Logs:** Los tokens de autenticación, cookies y claves en URLs se ofuscan automáticamente en los archivos de registro.
- **Concurrencia Thread-Safe:** Operaciones de red y decodificación aisladas en hilos secundarios Qt que evitan cualquier bloqueo de la interfaz de usuario.

---

##  Desarrollo y Pruebas

###  Requisitos Previos
- **Python 3.11, 3.12 o 3.13** (64-bit)
- **Git**

###  Configuración del Entorno de Desarrollo

```powershell
# 1. Clonar el repositorio
git clone https://github.com/adrianpalacios782-dotcom/descarga.git
cd descarga

# 2. Crear y activar el entorno virtual
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 3. Instalar el paquete en modo editable con herramientas de desarrollo
pip install -e ".[dev]"

# 4. Ejecutar la aplicación en modo desarrollo
python src/main.py
```

###  Ejecución de Pruebas Automatizadas

El proyecto cuenta con **820 pruebas automatizadas** que cubren los casos de uso, entidades de dominio, adaptadores de infraestructura y componentes visuales:

```powershell
# Ejecutar la suite completa de pruebas
pytest

# Ejecutar con reporte de cobertura
pytest --cov=src --cov-report=term-missing

# Verificación de tipos estricta con MyPy
mypy src
```

###  Compilación del Instalador (.exe)

Para compilar el binario con PyInstaller y generar el instalador final con Inno Setup:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build_release.ps1 -SkipSigning
```

El artefacto resultante se genera en:
- `installer/osvaldoDownloaderPro-1.5.8-Setup.exe`
- `dist/SHA256SUMS.txt`

La publicación también se puede automatizar por completo con GitHub Actions:
```powershell
git tag v1.5.8
git push origin v1.5.8     # dispara .github/workflows/release.yml
```
El workflow **no publica** si ruff, mypy o pytest fallan, si la versión del tag
no coincide con `src/__init__.py`, o si falta cualquiera de los dos assets.
Ver `docs/SIGNING.md` para el certificado de firma.

---

##  Arquitectura del Software

El proyecto sigue rigurosamente los principios de **Clean Architecture (Arquitectura Limpia)**, **Arquitectura Hexagonal (Puertos y Adaptadores)** y **Domain-Driven Design (DDD)**:

```
src/
├── domain/                  # Núcleo puro (Entidades, Value Objects, Puertos e Interfaces)
│   ├── entities/            # DownloadTask, MediaMetadata, FavoriteItem, FormatOption
│   ├── value_objects/       # Url, Quality, Resolution, Platform
│   └── ports/               # IDownloadEngine, IPlatformAdapter, ISettingsRepository...
├── application/             # Casos de uso de la aplicación
│   └── use_cases/           # AnalyzeUrlUseCase, DownloadMediaUseCase, ManageHistory...
├── infrastructure/          # Adaptadores concretos externos
│   ├── adapters/            # YtDlpDownloadEngine, FFmpegProcessAdapter, SQLite, Registry
│   ├── event_bus/           # InProcessEventBus (Publicador / Suscriptor desacoplado)
│   └── logging/             # Logger estructurado con sanitización de credenciales
└── presentation/            # Capa de interfaz de usuario (PySide6 / Qt6)
    ├── components/          # Widgets reutilizables, Sidebar, TitleBar, Cards, Dialogs
    ├── view_models/         # MVVM ViewModels y coordinadores de estado reactivos
    ├── views/               # InicioView, DescargasView, HistorialView, ConfiguracionView...
    └── styles/              # Generador de temas dinámicos (tokens, paletas, build_qss)
```

---

##  Licencia

Este proyecto está distribuido bajo la licencia **MIT**. Consulte el archivo [LICENSE](LICENSE) para más información.

---

<div align="center">
<b>osvaldoDownloaderPro Team © 2026</b><br>
<i>Diseñado con pasión para ofrecer la mejor experiencia de descarga multimedia en Windows.</i>
</div>
