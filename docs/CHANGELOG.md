# osvaldoDownloaderPro — Historial de Cambios (Changelog)

Todos los cambios notables realizados en este proyecto se documentan en este archivo.

## [1.5.8] - 2026-12-23

### Optimizado
- **Descarga de música / MP3 mucho más rápida:**
  - `AUDIO_CLIENT_STRATEGIES` prioriza `["android_vr"]` (1 sola petición sin descargar página web ni resolver retos JS) antes de caer al fallback multi-cliente.
  - Configurado `http_chunk_size` (2 MB en audio, 10 MB en video) para evitar el estrangulamiento HTTP de YouTube.
  - Caché de `_runtime_version()` por `(ruta, mtime_ns, tamaño)` en `js_runtime_detector.py` para no relanzar `deno --version` / `node --version` en cada descarga.
  - Descarga de carátula en hilo paralelo durante la descarga del audio, copia directa `-c:v copy` para carátulas JPEG, `-compression_level 5` en `libmp3lame`, polling de cancelación reducido a `50 ms` y eliminación del `probe_streams()` redundante al terminar MP3.

## [1.5.7] - 2026-12-23

### Corregido
- **Descarga de MP3 en 1 clic desde Audio y Recomendado:** la pestaña de audio ahora muestra `♪ Audio (MP3)` y las filas de audio reflejan el formato de salida real (`MP3 · 320 kbps` por defecto, o M4A/WAV/FLAC/OPUS según selección). Pulsar el botón **Descargar** en cualquier fila de audio o seleccionar la fila MP3 en **Recomendado** y pulsar **Iniciar descarga** ahora descarga `.mp3` en lugar de usar la extensión cruda de YouTube (`.webm`/`.m4a`).
- **Protección ante contenedores fuente no válidos en audio:** `YtDlpDownloadEngine._download_audio()` valida el formato de salida contra `("mp3", "m4a", "wav", "flac", "opus")` y convierte automáticamente orígenes como `webm` a `mp3`, evitando fallos de contenedor en FFmpeg.

## [1.5.6] - 2026-12-23

### Corregido
- **Conversión de audio M4A / WAV / FLAC / OPUS en FFmpeg:** corregido el error `[ipod] Could not find tag for codec mp3 in stream #0, codec not currently supported in container` causado al elegir M4A/WAV en Inicio mientras el preset profesional seguía en `MP3_320K`. Ahora el selector superior de contenedor/bitrate y el preset profesional se sincronizan bidireccionalmente, `audio_preset` solo se adjunta a descargas de audio y `_download_audio()` garantiza siempre que la extensión del archivo destino coincida con el códec objetivo.
- **Conexión duplicada de descargas en lote:** eliminada la doble conexión de `inicio_view.batch_requested` en `MainWindow` que podía abrir el diálogo de descargas por lote dos veces.
- **Tipado estricto y limpieza de diagnósticos (Pyright / Mypy / Ruff):** resueltos todos los errores y warnings de tipado en `src/` (`pyright --warnings src`: 0 errores, `mypy --strict`: 0 errores en 113 archivos, `ruff`: 0 errores), reemplazando lambdas sin tipar por slots/closures tipados y añadiendo pruebas de regresión en `tests/unit/infrastructure/test_audio_format_alignment.py` (818 pruebas en verde).

## [1.5.5] - 2026-12-23

### Añadido
- **Runtime JS embebido (`deno.exe`) y solver local `yt_dlp_ejs` incluidos en el build de release:** `osvaldoDownloaderPro.spec` ahora empaqueta `yt_dlp_ejs`, `js_runtime_detector.py` detecta runtimes embebidos junto al ejecutable (`app_dir`, `bin/`, `_internal/`), y `release.yml` + `build_release.ps1` + `installer.iss` descargan y distribuyen `deno.exe` automáticamente para que los clientes puedan resolver los retos JS de YouTube sin instalar Node.js.
- **Cliente `android_vr` en fallback nativo y estrategias de respaldo:** añadido `android_vr` (sin requerimiento de runtime JS ni sesión) en `ANONYMOUS_FALLBACK_CLIENTS`, `AUTHENTICATED_FALLBACK_CLIENTS`, `CLIENT_STRATEGIES`, `DOWNLOAD_CLIENT_STRATEGIES` y `PROBE_CLIENT_STRATEGIES` para evitar respuestas degeneradas (solo storyboards / recursos auxiliares).
- **Sesión de navegador vinculada automáticamente (sin `cookies.txt` manual).** La app detecta sola el navegador con **perfil activo** y le da su sesión a yt-dlp, de modo que las calidades altas dejan de depender de que el usuario exporte cookies a mano. Módulo reescrito `src\infrastructure\adapters\platforms\browser_detector.py`:
  - `BrowserSession` (navegador, perfil, almacén de cookies, bloqueo) con `usable`/`display_name`, `detect_browser_sessions()` y `detect_active_browser_session()`.
  - **Orden de prioridad: Chrome → Brave → Edge → Firefox** (`SESSION_BROWSER_ORDER`), y dentro de cada navegador, el **perfil activo**: en Chromium, `Local State → profile.last_used` (con `Default`/`Profile N` como alternativas); en Firefox, `profiles.ini` (`Default=1`). El almacén se busca en `<perfil>\Network\Cookies` (Chromium) y `Profiles\<perfil>\cookies.sqlite` (Firefox).
  - Se **mide la legibilidad** del almacén: en Windows, un navegador abierto mantiene su cookies bloqueado (`PermissionError [WinError 32]`, *"Could not copy Chrome cookie database"*), y la app lo detecta, degrada a la vía pública y lo explica, en lugar de romperse.
  - La sesión se aplica como `cookiesfrombrowser` **solo en YouTube** (`AUTOMATIC_SESSION_ENABLED` en `YouTubeAdapter`): el resto de plataformas no cambia de comportamiento. Prioridad de cookies: `cookies.txt` > navegador configurado > sesión automática.
- **Runtime JS garantizado para los retos de firma (n-token).** Nuevo módulo compartido `src\infrastructure\adapters\media\js_runtime_detector.py`, usado por el análisis y por el motor de descarga: detecta `deno`, `node`, `quickjs` (binario `qjs`) y `bun`, y **valida la versión mínima que exige yt-dlp 2026.x** (`node ≥ 22`, `deno ≥ 2.3`, `quickjs ≥ 2023-12-9`, `bun ≥ 1.2.11`). Sin runtime no se pueden resolver los retos de firma y las calidades altas se pierden. En Windows se busca además Node.js en sus rutas habituales cuando no está en el `PATH`.
- **Indicador de estado de sesión en la interfaz (sustituye al banner de cookies).** El banner *"¿Esperabas calidades superiores? Cargar cookies.txt"* se reemplaza por un indicador que informa del estado real: **sesión vinculada** (navegador y perfil en uso), **bloqueada** (el navegador está abierto: hay que cerrarlo) o **no disponible** (no hay navegador con perfil activo). Nuevo value object `src\domain\value_objects\session_status.py` (`SessionState` LINKED/BLOCKED/UNAVAILABLE + `SessionStatus`), que viaja hasta la vista en `MediaMetadata.session_status`. El botón de `cookies.txt` queda como **último recurso**: solo se ofrece cuando no hay sesión vinculada.
- **Capa 1 (sin cookies): fallback nativo de yt-dlp + saltos del extractor.** Nuevo módulo `src\infrastructure\adapters\platforms\youtube_client_strategy.py` que centraliza la política de clientes de YouTube para que el **análisis y la descarga usen exactamente la misma configuración** (antes cada uno tenía la suya, y la descarga podía no bajar la calidad que el análisis había prometido). La política se materializa en `extractor_args['youtube']`:
  - `player_client`: **lista** de clientes (`web_embedded` → `ios` → `android` → `web`). yt-dlp los prueba **en orden dentro de una sola extracción** y **fusiona sus formatos**; un bot-check en un cliente no aborta la extracción (`_video.py::_extract_player_responses` captura el `ExtractorError` y continúa). Sustituye a las 7 extracciones secuenciales por estrategia, que eran 7 requests extra a YouTube.
  - `player_skip`: **vacío por defecto** (`DEFAULT_PLAYER_SKIP = []`). Ver "Corregido" para la evidencia que motivó el cambio.
- **`docs/YOUTUBE_QUALITY.md`:** documento con el diagnóstico completo del tope de 360p en visita anónima, la tabla de política GVS por cliente de yt-dlp 2026.08.19 y el procedimiento de verificación.
- **Capa 2 (con cookies): reintento automático del análisis con la sesión del navegador.** El motor de descarga ya reintentaba con el navegador detectado cuando el error era recuperable con cookies, pero el **análisis no lo hacía**: era el único hueco por el que un bot-check o un age-gate bloqueaban el análisis aunque el usuario tuviera la sesión abierta en Chrome. Ahora `BasePlatformAdapter` aplica la misma lógica:
  - Se reutiliza la clasificación de dominio `ErrorClassifier.classify(...).is_cookie_recoverable` (bot-check, restricción de edad, "inicia sesión", contenido de miembros, contenido privado, error de cookies); **no se reimplementan los patrones**.
  - El reintento solo ocurre si **no hay ninguna cookie configurada** (ni `cookiefile` existente ni `cookies_from_browser`): si el usuario ya eligió su sesión, no se le cambia a escondidas.
  - Solo se reintenta la **primera estrategia** (`COOKIE_RETRY_STRATEGIES = 1`), que es el fallback nativo multi-cliente: si el bloqueo es de IP, ningún cliente lo resuelve y repetir la escalera solo multiplica la espera.
  - Se aplica también al **análisis de listas de reproducción** (`analyze_playlist`), que hasta ahora ni siquiera degradaba.
  - El **mensaje de error final** dice qué se intentó (navegador usado, o que no se encontró ninguno) y qué hacer, en lugar del texto genérico de "restringido temporalmente".
- **Artefacto portable en `.zip` en cada release:** `release.yml` empaqueta la salida de PyInstaller (`dist\osvaldoDownloaderPro`) en `osvaldoDownloaderPro-<version>-portable.zip` con `shutil.make_archive` (stdlib de Python, siempre presente en el runner y más tolerante con rutas largas que `Compress-Archive`). El ZIP se publica con `softprops/action-gh-release@v3` **después** de `publish_release.ps1`, que ya crea la release con sus notas y sus dos assets obligatorios; al no pasarle `body`, la acción conserva las notas ya escritas.
- **Gate estricto de assets en `release.yml`:** cada asset se valida por **existencia y tamaño mínimo de 1 MB** (el `SHA256SUMS.txt` solo por existencia, porque es texto). Verificado con tres casos: todo válido → exit 0; ZIP truncado (500 KB) → exit 1; ZIP ausente → exit 1.
- **Disparador de release endurecido:** la publicación automática pasa de `v*` a `v*.*.*`, de modo que un tag suelto (`v`, `v1`) no puede lanzar una build con la versión desincronizada de `src\__init__.py`.
- **`docs/EXTERNAL_REPOS.md`:** guía de operaciones de los dos repositorios externos (`app_tarija` y `pepokita`) con los comandos Git exactos, el estado verificado de cada uno y **el comando de recuperación de cada operación destructiva** (`git stash pop`, `git reset --soft HEAD~1`, `git rebase --abort`).

### Corregido
- **Cookies bloqueadas en descarga (Video y MP3) y listas de reproducción:** `_download_audio`, `_download_video`, `_probe_available_formats` y `analyze_playlist` ahora reintentan automáticamente sin `cookiesfrombrowser` ante errores de lectura/DPAPI de Chrome o Edge abiertos, evitando fallos en bucle y respetando cancelaciones (`DownloadCancelled`) de inmediato.
- **Descarga en lote de Solo Audio (MP3):** `MainViewModel.process_batch_downloads` ahora usa extensión `.mp3` y `AudioPreset.MP3_320K` al seleccionar *"Solo Audio (MP3)"* en lugar de pasar contenedores `.webm`/`.m4a` incompatibles con `libmp3lame`.
- **Conversión de audio (MP3/FLAC/OPUS) y fallback de `imageio-ffmpeg`:** `FFmpegProcessAdapter._is_safe_binary` acepta nombres de binario de `imageio-ffmpeg` (ej. `ffmpeg-win-x86_64-v7.1.exe`), `extract_audio_sync` soporta `flac` y `opus`, y el reintento sin carátula en `convert_audio_with_metadata_sync` conserva los metadatos ID3 y detecta la extensión real de la miniatura (`.jpg`/`.png`/`.webp`).
- **Actualización de motor `yt-dlp` en caliente:** se informa explícitamente al usuario cuando es necesario reiniciar la aplicación para activar la nueva wheel descargada.
- **Error de `mypy --strict` y limpieza de código muerto:** corregido `no-any-return` en `BasePlatformAdapter._extract_playlist_info` y eliminados métodos/iconos/constructos sin uso en `ffmpeg_adapter.py`, `app_icons.py`, `inicio_view.py`, `main_view_model.py`, `sidebar.py` y componentes de presentación.
- **`player_skip` era la causa del tope de 360p (evidencia medida, yt-dlp 2026.08.19, vídeo `TR3Vdo5etCQ`).** La política anterior saltaba `["webpage", "configs"]` en la vía anónima "para ahorrar una request por cliente". Medido: con `skip=["configs"]` el cliente `web_embedded` **falla con "Error code: 152"**, y con `skip=["initial_data"]` el ladder **colapsa a `[360]`**. Por eso `DEFAULT_PLAYER_SKIP` pasa a ser **`[]`** (no se salta nada): el salto queda como capacidad configurable, no como comportamiento por defecto. Medido con `web_embedded` + `skip=[]`: ladder `[144, 240, 360, 480, 720, 1080, 1440, 2160]`, `ids_2160 = ['313', '401']` y **4 audios separados** (n = 30). La lista de clientes propuesta por el usuario (`android, ios, web_creator, web`) tampoco resolvía el problema: seguía dando `[360]`.
- **Falta `web_embedded` en la política de clientes:** es el cliente que **no exige PO token en ningún protocolo** y el único que entrega el ladder completo sin sesión. La política queda `ANONYMOUS_FALLBACK_CLIENTS = ["web_embedded", "ios", "android", "web"]` y `AUTHENTICATED_FALLBACK_CLIENTS = [... , "web_creator"]` (`web_creator` tiene `REQUIRE_AUTH: True`: solo con cookies). El salto ya **no depende de la vía** (anónimo o autenticado): la evidencia medida degrada el ladder en ambos casos, así que se elimina el parámetro `anonymous` de `build_youtube_extractor_args`.
- **Tope de 360p en visita anónima (videos musicales en 4K):** causa raíz identificada en la política de PO token de los clientes. Los clientes por defecto de yt-dlp 2026.x son `_DEFAULT_CLIENTS = ('visionos', 'web')`, y **ambos exigen PO token para DASH**; sin token, YouTube recorta el ladder a 360p y solo entrega storyboards (reproducido en sandbox: ladder `[27, 45, 90, 180, 360]` con `mweb`/`web_safari`, idéntico al síntoma reportado). La Capa 1 lo corrige con clientes que **no exigen PO token**: `web_embedded` (sin token en ningún protocolo) e `ios` (DASH sin token).
- **`tv_embedded` ya no existe en yt-dlp 2026.x:** el nombre se traducía a un warning *"Skipping unsupported client"* que consumía una request de red sin obtener nada. Ahora `LEGACY_CLIENT_ALIASES` lo traduce a **`tv_downgraded`** (TVHTML5 degradado), su equivalente vigente y el único de la familia TV que **no exige PO token** — `tv_simply` (TVHTML5_SIMPLY) sí lo exige para DASH/HTTPS, por lo que sus formatos se descartan sin token. La traducción se aplica antes de filtrar, así que la configuración literal `["ios", "tv_embedded", "web"]` funciona tal cual.
- **El botón de cookies rápido ya no muta los demás adaptadores:** `PlatformRegistry.set_cookie_file` seguía propagando el `cookies.txt` a los 7 adaptadores registrados, de modo que cargar un archivo para una plataforma reescribía el `cookiefile` de las demás. Se añade `set_cookie_file_scoped(cookiefile, url)`, que aplica el archivo **solo** al adaptador de esa URL, y `MainViewModel.apply_settings(settings, scope_url=None)` lo usa cuando conoce la URL analizada. El motor de descargas sigue recibiendo el archivo de forma global (descarga de cualquier plataforma) y `cookies_from_browser` permanece intacto en todos los adaptadores.
- **Adaptador de TikTok: copia desacoplada del bloque de opciones:** `_build_ydl_opts` trabaja ahora sobre un `copy.deepcopy` de las opciones de la clase base, de modo que el overlay de TikTok no puede mutar por referencia estructuras anidadas (`extractor_args`, `js_runtimes`, `remote_components`) que comparten estado con la base. El runtime se re-afirma de forma explícita mediante la constante `RUNTIME_KEYS = ("remote_components", "js_runtimes", "ffmpeg_location")`.
- **`docs/CLEANUP.md` con datos verificados:** el prototipo `YTDownloaderPro` mide **3,26 MB, 437 archivos, sin Git**, con última escritura el **19-oct-2026 22:04** (no agosto de 2026, como decía la versión anterior). El ZIP de respaldo ahora se genera con timestamp real (`Get-Date -Format "yyyyMMdd-HHmmss"`) en vez de un nombre fijo, y la comprobación de integridad verifica **el CRC de cada entrada** descomprimiendo el archivo entero, además de comparar el número de entradas con el de archivos del origen.
- **Detección del perfil activo en Chromium (índice del perfil "Profile N"):** el filtro de perfiles usaba `entry[7:]` sobre el nombre `"Profile N"`, que en realidad tiene **8 caracteres** antes del número (`"Profile "`), de modo que `isdigit()` era falso y **los perfiles secundarios no se detectaban nunca** (solo `Default`). Corregido a `entry[len("Profile "):]`, y la ordenación usa la misma clave.

### Optimizado
- **Una sola extracción para el fallback:** `CLIENT_STRATEGIES` pasa de 7 estrategias (7 extracciones secuenciales = 7 requests) a un fallback nativo multi-cliente como primer peldaño, seguido de reintentos aislados (`tv_downgraded`, `tv_simply`, `android`, `mweb`) para el caso de que la extracción entera falle por IP bloqueada. El motor de descargas y el sondeo previo replican la misma escalera, con lo que la calidad validada en el sondeo es la que se descarga.
- **`release.yml` documenta y separa las etapas:** los jobs `quality` → `build` → `publish` pasan a estar comentados con el flujo real (empaquetado → gate estricto → publicación con `gh` + `softprops` → verificación por API de los tres assets, con el mínimo de 1 MB comprobado también en remoto).

### Calidad
- 763 pruebas automatizadas en verde (34 nuevas), `ruff` sin errores y `mypy --strict` sin errores en 111 archivos fuente.
- Pruebas nuevas: contrato completo de la Capa 1 (`player_skip` presente y con valores reconocidos por yt-dlp, no aplicado con cookies, aplicado de nuevo al reintentar sin cookies del navegador, `tv_embedded` traducido, orden de clientes preservado, análisis y descarga con la misma política, sin fuga del bloque `youtube` a TikTok ni a otras plataformas) y contrato completo de la Capa 2 (reintento con el navegador detectado, no reintento si ya hay archivo de cookies o navegador configurado, no reintento para errores que las cookies no arreglan, reintento de una sola estrategia, degradación con aviso cuando el navegador está abierto, override de navegador en las opciones, mensaje final que nombra el navegador probado) y el resto de las de la tanda anterior (aislamiento de la copia de TikTok, alcance del archivo de cookies por adaptador, propagación del `scope_url`).
- Los fakes de prueba indexan ahora por la **lista completa** de `player_client` (no por el primer elemento), de modo que distinguen el fallback nativo de una estrategia de un solo cliente.
- Lógica de empaquetado y gate probada localmente antes de subirl: ZIP generado con la estructura `osvaldoDownloaderPro/` correcta y gate validado en los tres escenarios (válido / truncado / ausente).

## [1.5.4] - 2026-10-21

### Añadido
- **CI y publicación automatizada en GitHub Actions:**
  - `.github/workflows/ci.yml`: gate de calidad (ruff + mypy `--strict` + pytest) en cada push y PR a `main`.
  - `.github/workflows/release.yml`: pipeline de 3 jobs (`quality` → `build` → `publish`) que compila el instalador en `windows-latest`, **verifica que existan los dos assets obligatorios** (`osvaldoDownloaderPro-<version>-Setup.exe` y `SHA256SUMS.txt`) y publica la release comprobando por API que los assets quedaron disponibles. La release v1.5.3 quedó vacía justamente porque no existía este automatismo.
  - Descarga automática de `ffmpeg.exe`/`ffprobe.exe` en el runner (están en `.gitignore` por ser binarios de terceros).
- **Documentación de firma Authenticode** (`docs/SIGNING.md`): configuración de `scripts\signing.config.json` con certificado real (almac de Windows o PFX) y flujo de autofirmado de pruebas para desarrollo local.
- **Documentación de limpieza segura** (`docs/CLEANUP.md`): comandos de respaldo, verificación y borrado del prototipo `YTDownloaderPro` y de los repositorios externos con cambios sin commitear.

### Corregido
- **Publicación de releases en CI (`scripts/publish_release.ps1`):** el script abortaba con `NativeCommandError` antes de crear la release. Con `$ErrorActionPreference = "Stop"`, redirigir el stderr de un comando nativo con `2>&1` convierte cualquier escritura en stderr en una excepción terminante, y `gh release view` escribe `release not found` en stderr **cuando la release es justamente la que hay que crear** (caso normal de la primera publicación). El script moría en la comprobación "ya existe?" sin llegar a crearla. Ahora todas las llamadas a `gh` pasan por un helper `Invoke-Gh` que separa stdout de stderr y decide por código de salida, con mensajes de error propios para cada paso.
- **Adaptador de TikTok:** `TikTokAdapter._build_ydl_opts()` reconstruía el bloque de opciones de yt-dlp desde cero y perdía `remote_components` (solver EJS), `js_runtimes` (Node/Deno) y `ffmpeg_location`. Ahora llama a `super()` y solo añade encima los encabezados `Referer`/`Origin` de TikTok.
- **Las cookies rápidas ya no borran el navegador global:** `apply_settings` es ahora semántico de **presencia** (solo toca las claves presentes en el diccionario). Antes, el botón de `cookies.txt` de Inicio llamaba `apply_settings({"cookies_file": path})`, lo que terminaba en `set_cookies_from_browser(None)` y vaciaba el navegador de cookies en el motor de descargas y en los 7 adaptadores durante toda la sesión.
- **Clientes de YouTube `ios` y TV embebido:** se integran `ios` y `tv_simply` en `CLIENT_STRATEGIES`. El parche heredado usaba `tv_embedded`, nombre que **ya no existe** en yt-dlp 2026.x: se descartaba con un warning y consumía una request sin obtener nada. Ahora el adaptador consulta `INNERTUBE_CLIENTS` y filtra los clientes no soportados antes de llamar a yt-dlp.

### Optimizado
- **Gate de coherencia del checksum:** `publish_release.ps1` comprueba ahora que el SHA256 del instalador que se va a subir sea **exactamente** la línea que declara `SHA256SUMS.txt`. Si no coinciden, la publicación se aborta: una release con checksum incoherente es indistinguible de una manipulada para el usuario que verifica la descarga, y la app instalada rechazaría la actualización.
- **Artefactos de CI con nombre único por run:** el artefacto del instalador pasa a llamarse `osvaldoDownloaderPro-release-<run_id>`, de modo que dos runs solapados del mismo tag no pueden pisarse ni dejar que el job `publish` suba un binario procedente de otro run.
- **PO Token y Visitor Data funcionales:** ambas credenciales de sesión de YouTube estaban declaradas en el constructor pero nunca se usaban. `YouTubeAdapter` las inyecta ahora como `extractor_args` (formato `CLIENT.CONTEXT+TOKEN`), que es donde yt-dlp las lee.
- **`scripts\build_release.ps1`:** busca `ISCC.exe` en varias rutas (LOCALAPPDATA, `Program Files (x86)`, `Program Files`) para funcionar también en el runner de Actions, y elimina los instaladores de versiones anteriores (12 `Setup.exe` obsoletos = 1.4 GB acumulados).
- **`scripts\publish_release.ps1`:** nuevo parámetro `-Repo` (lo usa el workflow) y notas de uso actualizadas.
- **`pyproject.toml`:** PyInstaller entra en el extra `dev` (necesario para compilar en CI).

### Calidad
- 701 pruebas automatizadas en verde (26 nuevas), `ruff` sin errores y `mypy --strict` sin errores en 110 archivos fuente.
- Workflow de CI ejecutado en GitHub Actions: `Lint + tipos + tests` en verde.
- **Timeouts flaky en el job `quality` del workflow de Release (corregidos):** `tests/integration/test_download_engine.py` parcheaba `time.sleep` sobre el **módulo `time` completo** y nunca lo restauraba. El parche sobrevivía al test y convertía el sondeo de `_wait_for` en un *busy-wait* que saturaba una CPU y robaba tiempo de CPU al hilo de descarga; con un presupuesto de espera de 8 s, en un runner de 2 vCPU (57 s de suite frente a 31 s en local) los dos tests de descarga expiraban. No era un fallo funcional del motor: el mismo commit pasó el job de CI y falló el de Release. Ahora `time.sleep` se parchea con `monkeypatch` (se revierte al terminar el test), `_wait_for` espera con `threading.Event.wait()` (bloqueo real del SO, sin busy-wait) y `time.monotonic()`, el presupuesto sube a 30 s, y un fixture autouse en `tests/conftest.py` restaura `time.sleep` tras cada test como red de seguridad. Se añade `tests/unit/test_test_hygiene.py` como test de regresión del antipatrón.
- El job `quality` de `release.yml` queda **idéntico** al de `ci.yml` (Node + gate de coherencia de versión) para que ambos no diverjan, y ambos workflows ejecutan pytest con `--durations=10` para poder diagnosticar cualquier futura caída.

## [1.5.3] - 2026-10-20

### Añadido
- **Desbloqueo rápido de calidades con `cookies.txt`:** nuevo botón en `InicioView` para seleccionar un archivo `cookies.txt` y re-analizar la URL al instante, sin salir de la pantalla de inicio. Persiste el ajuste y lo aplica en caliente a los adaptadores.
- **Aviso de bloqueo de cookies del navegador:** cuando en Windows no se pueden leer las cookies de Chrome/Edge (navegador abierto), la app lo comunica con un mensaje explícito y ofrece cargar un `cookies.txt` como alternativa.
- **Soporte de cookies en TikTok:** `TikTokAdapter` envía `cookiefile` o `cookiesfrombrowser`, más los encabezados `Referer`/`Origin`, para reducir bloqueos y recuperar todas las calidades.

### Corregido
- **Tema claro:** `QPlainTextEdit` y `QTextEdit` respetan la paleta del tema y ya no muestran fondo oscuro en modo claro.

### Calidad
- Sincronización de versión entre `src/__init__.py`, `scripts/version_info.txt`, `installer.iss` y `README.md` (el build de releaseaba de forma abortada por desincronización).
- Hook `pre-push` versionado en `.githooks/` que muestra el destino del push, y `LOCAL-SETUP.md` documentando la carpeta canónica local.

## [1.5.2] - 2026-10-19

### Optimizado y Mejorado
- **Optimización de formatos YouTube (Anti-Bot / SABR / EJS):**
  - Integración nativa de Node.js y ejecutor JavaScript EJS (`yt-dlp-ejs>=0.8.0`) con `remote_components = ["ejs:github"]` para solventar los retos antibot y de firma `n-challenge` de YouTube a velocidad nativa.
  - Inyección automática y robusta de la ubicación de FFmpeg (`ffmpeg_location`) en `BasePlatformAdapter` y `YtDlpDownloadEngine`, asegurando la disponibilidad del procesador para combinar pistas DASH (1080p, 1440p, 4K) y audio.
  - Blindaje en la normalización de formatos de video para soportar flujos con atributos de altura nulos sin degradación.
  - Detección preventiva de restricciones anónimas de YouTube (videos limitados a 360p) con banner informativo contextual en `InicioView`.
- **Armonización de interfaz y documentación:**
  - Consistencia en el nombre de la sección de ajustes de sesión: `Avanzado (Sesión y Cookies)` tanto en la interfaz gráfica como en los mensajes descriptivos.
  - Nueva documentación completa en `docs/COOKIES.md` explicando cómo exportar cookies de sesión con la extensión segura `Get cookies.txt LOCALLY` para desbloquear 1080p, 4K y 60 FPS en videos protegidos.

## [1.5.1] - 2026-10-13

### Corregido
- **Cierre ordenado de la cola de descargas:** nuevo `DownloadQueueManager.shutdown()` que cancela las tareas activas y en cola, se desuscribe del bus de eventos y espera al `QThreadPool`, invocado desde `main.py` antes de cerrar la base de datos. Evita que la aplicación quede bloqueada al salir durante una descarga.
- **Carga de miniaturas sin hilos residuales:** el cargador de miniaturas rastrea sus hilos de trabajo (con liberación vía `atexit`), eliminando hilos de red vivos al terminar el proceso que podían causar un fallo nativo en Windows.

### Añadido
- **Configuración global de pruebas (`tests/conftest.py`):** crea el directorio temporal requerido por `--basetemp`, comparte una única `QApplication` de sesión con limpieza ordenada de widgets y neutraliza la red, permitiendo ejecutar la suite en un clon limpio sin errores ni fallos al finalizar el intérprete.

### Calidad
- `ruff` y `mypy --strict` sin errores (110 archivos fuente). 675 pruebas automatizadas en verde.
- Limpieza de imports no usados y de un test duplicado.

## [1.4.0] - 2026-09-07

### Añadido & Optimizado (Recorte de Tiempo en Vivo y Descarga por Segmentos - Lossless Time-Clipper)
- **Recorte de Tiempo en Vivo y Descarga por Segmentos (Lossless Time-Clipper):**
  - Permite recortar y descargar exclusivamente intervalos específicos de tiempo (ej. de 01:25 a 03:40) sin descargar archivos multimedia completos de horas o gigabytes.
  - Value Object inmutable `TimeRange` en el dominio con propiedades `duration`, `to_section_spec()` (`*HH:MM:SS-HH:MM:SS`), `format_range()` e invariantes matemáticas estrictas.
  - Aceleración en `YtDlpDownloadEngine` mediante `download_ranges` de yt-dlp y precisión de keyframes FFmpeg (`force_keyframes_at_cuts = True`).
  - Nuevo caso de uso `DownloadMediaUseCase` y entidad `DownloadRequest` desacoplada para parametrización flexible en la capa de aplicación.
  - Componente PySide6 interactivo `TimeRangeSelectorWidget` integrado en `InicioView` con slider dual interactivo (`DualRangeSlider`), chips de presets rápidos (`Primer minuto`, `Últimos 30s`, `Clip de 1 min`, `Restablecer todo`), duración calculada en tiempo real y validación visual inline.
  - 100% de sincronización con los temas visuales (Oscuro Multimedia, Oscuro OLED y Claro Moderno) vía `get_current_palette()`.

## [1.3.0] - 2026-09-07

### Añadido & Optimizado (Modernización y Expansión Integral)
- **Expansión Universal de Plataformas y Modo Genérico Seguro:**
  - Reconocimiento nativo y badges dedicados para **X / Twitter** (`x.com`, `twitter.com`, `t.co`), **Reddit** (`reddit.com`, `v.redd.it`), **Vimeo** (`vimeo.com`), **SoundCloud** (`soundcloud.com`), **Pinterest** (`pinterest.com`, `pin.it`), **Dailymotion** (`dailymotion.com`, `dai.ly`), **Bilibili** (`bilibili.com`, `b23.tv`), **Bluesky** (`bsky.app`), y **Threads** (`threads.net`).
  - Modo `Generic` seguro que permite analizar y descargar desde cualquier sitio web público compatible con yt-dlp.
  - Blindaje estricto anti-SSRF: bloqueo de localhost, direcciones privadas RFC 1918, loopback, redes link-local (`169.254.x.x`), rangos reservados, multicast, puertos peligrosos y TLDs internos reservados (`.local`, `.internal`, `.lan`, etc.).
  - `GenericAdapter` mejorado para inferir dinámicamente el nombre de plataforma y extractor de yt-dlp.
- **Resiliencia en Persistencia SQLite y Paginación:**
  - Sustitución de `INNER JOIN format_options` por `LEFT JOIN format_options` en `SqliteDownloadRepository`, garantizando que ninguna tarea histórica quede oculta por discrepancias menores de formato.
  - Nuevos métodos `get_paginated(limit, offset, search_query, platform_filter, order_by, descending)` y `count()` con consultas 100% parametrizadas y ordenamiento validado contra lista blanca.
- **Sincronización Completa del Sistema de Temas (Claro / Oscuro / OLED):**
  - Refactorización de `ThumbnailLabel` (`thumbnail_loader.py`) sustituyendo colores hexadecimales oscuros hardcodeados por tokens dinámicos de `get_current_palette()`.
  - Conexión reactiva en `ThumbnailLabel.changeEvent` para redibujado instantáneo al conmutar entre Claro Moderno, Oscuro Multimedia y Oscuro OLED.
  - Eliminación de estilos forzados en `PlaylistDownloadDialog`, `BatchDownloadDialog`, `UpdateDialog` y menús contextuales (`QMenu`), permitiendo herencia pura de los tokens de diseño.
- **Rendimiento de Descargas y Drag & Drop Intuitivo:**
  - Configuración de fragmentos concurrentes DASH/HLS (1 a 8 fragmentos, por defecto 4) en `ConfiguracionView` y `YtDlpDownloadEngine`, persistida en `SettingsRepository`.
  - Soporte para Drag & Drop (arrastrar y soltar) tanto de URLs individuales como de archivos `.txt` masivos directamente sobre `InicioView` y `MainWindow` con retroalimentación visual en tiempo real.

## [1.2.2] - 2026-09-07

### Añadido & Optimizado
- **Tema Claro (Claro Moderno):**
  - Soporte completo y nativo para modo claro con paleta de alto contraste `#F8FAFC`, superficies `#FFFFFF` y tipografía nítida `#0F172A`.
  - Conmutación instantánea y vista previa en tiempo real al seleccionar el tema en la sección Apariencia.
- **Persistencia y Sincronización Global del Tema:**
  - Carga transparente del tema configurado al iniciar la aplicación y propagación reactiva en todas las vistas y componentes.

## [1.2.1] - 2026-09-07

### Corregido & Optimizado
- **Escalado y Diseño Visual de la Interfaz:**
  - Integración de `QScrollArea` elástico en `ConfiguracionView` eliminando la compresión vertical de tarjetas en cualquier resolución de pantalla.
  - Estandarización de alturas (`36px`) y anchos mínimos en selectores (`QComboBox`, `QSpinBox`) para garantizar tipografía nítida y legible.
  - Expansión horizontal al 100% de los campos de ruta de carpetas y archivos de cookies.
- **Rendimiento de Descarga Acelerado:**
  - Descarga concurrente de 4 fragmentos DASH/HLS (`concurrent_fragment_downloads: 4`) en `YtDlpDownloadEngine` para descargas ultrarrápidas en YouTube, Twitch, Kick y TikTok.
  - Buffer de E/S de 64 KB y troceado HTTP de 10 MB optimizado.
- **Manejo de Errores y Robustez:**
  - Corrección de la variable `plat_name` en `BasePlatformAdapter` para avisos de contenido restringido (+18).

## [1.2.0] - 2026-09-07

### Añadido
- **Nuevas Plataformas Soportadas:**
  - **Twitch** (`twitch.tv`, `clips.twitch.tv`): Soporte nativo para clips, directos (VODs) y videos bajo demanda.
  - **Kick** (`kick.com`): Soporte nativo para clips, transmisiones y grabaciones de canales.
  - Insignias de plataforma (Spotlight badges), colores de acento y filtros dedicados en `HistorialView`.
- **Descarga de Playlists y Álbumes:**
  - Detección automática de enlaces de listas de reproducción con `PlaylistMetadata` y `PlaylistEntry`.
  - Diálogo modal interactivo `PlaylistDownloadDialog` con selección masiva/individual de videos, selector de calidad unificado y encolamiento por lotes.
- **Conversor de Audio Profesional con Metadatos ID3 y Carátula:**
  - Nuevos presets avanzados de audio (`MP3 320k`, `MP3 192k`, `FLAC Lossless`, `WAV PCM`, `M4A/AAC`, `OPUS`).
  - Incrustación automática de etiquetas ID3v2 (Título, Artista, Álbum) y carátula oficial en el contenedor de audio final vía FFmpeg.
- **Recortador de Fragmentos por Intervalo de Tiempo:**
  - Objeto de valor `TimeRange` con parseo flexible de marcas de tiempo (`MM:SS`, `HH:MM:SS`).
  - Recorte rápido sin pérdida con fallback a re-codificación precisa para descargar fragmentos específicos (`Desde` / `Hasta`).
- **Limitador de Velocidad de Descarga (Throttling):**
  - Configuración global de ancho de banda en `ConfiguracionView` (`Sin límite`, `50 MB/s`, `20 MB/s`, `10 MB/s`, `5 MB/s`, `2 MB/s`, `1 MB/s`, `500 KB/s`) con persistencia en SQLite.
- **Actualizador del Motor yt-dlp en 1 Clic:**
  - Botón de actualización directa del motor en `AcercaDeView` y `ConfiguracionView`.
  - Descarga e instalación atómica de wheel oficial con validación criptográfica SHA-256 e importación dinámica sin reiniciar la aplicación.

---

## [1.1.0] - 2026-08-29

### Añadido
- **Subtítulos y Accesibilidad:** Detección automática de pistas de subtítulos manuales y autogeneradas con `SubtitleTrack`. Opciones de incrustación directa en el video vía FFmpeg (`FFmpegEmbedSubtitle`) o descarga externa convertida a `.srt`.
- **Descargas Masivas (Batch):** Nuevo diálogo modal `BatchDownloadDialog` con área de texto multilínea e importación de listas `.txt` para encolamiento asíncrono respetando la cola de concurrencia.
- **Sistema de Favoritos:** Persistencia en SQLite (`user_favorites`), botón dinámico de guardado (`♡ Guardar` / `♥ En Favoritos`) y pantalla `FavoritosView` interactiva con descarga en 1 clic.
- **System Tray y Notificaciones:** Integración en segundo plano con `AppTrayIcon`, notificaciones Toast nativas en Windows al finalizar descargas y opción de minimizar a la bandeja al cerrar.
- **Historial Interactivo:** Menú contextual (clic derecho) y doble clic en `HistorialView` con acciones de reproducción local, localización en explorador de Windows, re-descarga y borrado en SQLite.
- **Configuración y Cookies:** Persistencia en SQLite (`user_settings`) e inyección de `--cookies-from-browser` (Chrome, Edge, Firefox, Brave) para contenido protegido o con restricciones de edad.

### Seguridad y Optimización
- **Protección de Archivos en Windows:** Prevención de denegación de servicio por nombres de dispositivo reservados (`CON`, `PRN`, `AUX`, `NUL`, `COM1-9`, `LPT1-9`) en `filename_sanitizer`.
- **Tipado Estricto y Calidad:** 0 errores en MyPy modo `--strict` sobre 98 módulos y linter Ruff completamente en verde.
- **Suite de Pruebas:** 560 pruebas unitarias, de integración y E2E superadas al 100% con cero advertencias (`ResourceWarning` erradicado).

---

## [1.0.4] - 2026-08-29

### Añadido
- **Identidad de Marca:** Integración del nuevo icono oficial **ODP PRO** (diseño squircle moderno, hexágono cian y flecha de descarga) en el ejecutable (`icon.ico`), instalador y accesos directos.
- **Presentación:** Icono de la marca en la barra de título personalizada y soporte de agrupación en la barra de tareas de Windows (`AppUserModelID`).
- **Instalador:** Accesos directos de escritorio y menú inicio configurados para referenciar directamente `assets\icon.ico`.

---

## [1.0.3] - 2026-08-28

### Mejorado
- **Presentación:** Rediseño integral de la pantalla de análisis y descarga (`InicioView`) con arquitectura modular (`ContentPreviewCard`, `FormatTableHeader`, `FormatTableRow`, `DownloadConfigWidget`).
- **Presentación:** Solucionado el colapso vertical de las filas de formato mediante alturas mínimas garantizadas y contenedor responsive con `QScrollArea`.
- **Formatos:** Nueva tabla estructurada de formatos con columnas técnicas claras (`ELEGIR`, `CALIDAD`, `FORMATO`, `TAMAÑO`, `CÓDEC`, `FPS`, `ESTADO`) y selector circular visible con acento moderno.
- **Configuración de Descarga:** Incorporación del campo para editar y personalizar el nombre de archivo final con sanitización automática para Windows.
- **Descarga:** Botón principal de descarga destacado con feedback inmediato y nota informativa de tamaño aproximado.

---

## [1.0.2] - 2026-08-28

### Corregido
- **Presentación:** Solucionado `SyntaxError` en hoja de estilos QSS (`theme.py`) que impedía la carga de estilos.
- **Motor de Descarga:** Corregido error de desempaquetado de tupla y prevención de borrado accidental de archivo en `_canonicalize_final_path`.
- **Presentación:** Restaurada la preservación del título real del video en los archivos descargados (`_build_video_request`).
- **Concurrencia:** Comunicación asíncrona segura con `Signal` de Qt en la comprobación de FFmpeg (`MainWindow`).
- **Seguridad:** Validación anti-spoofing en detección de plataforma basada exclusivamente en `hostname` de la URL (`Url.detect_platform`).
- **Adaptadores:** Optimización del ciclo de clientes para ejecutar rotación anti-bot únicamente en YouTube, previniendo rate-limiting innecesario en Facebook e Instagram.
- **Infraestructura:** Conexión del namespace de logs de proyecto al archivo rotativo y filtro de datos sensibles (`logger_config.py`).

---

## [1.0.1] - 2026-08-22

### Añadido
- **Presentación:** Rediseño visual integral de la interfaz: sistema de diseño con tokens (`src/presentation/styles/theme.py`), QSS generado por builder y paleta preparada para futuro modo claro.
- **Presentación:** Barra de título personalizada (frameless) con controles minimizar/maximizar/cerrar y arrastre nativo de ventana.
- **Presentación:** Sidebar rediseñado con grupos PRINCIPAL / BIBLIOTECA / SISTEMA, etiquetas de sección y pie con la versión.
- **Presentación:** Inicio renovado: héroe "¿Qué quieres descargar?", campo URL grande con botón Pegar, validación en línea, banner de enlace del portapapeles y microinteracciones.
- **Presentación:** Descargas con tarjetas modernas, velocidad destacada y estado vacío elegante; Historial, Favoritos, Configuración y Acerca de pulidos.
- **Testing:** Suite ampliada a 349 pruebas (incluye 8 nuevas para el sistema visual).

### Corregido
- Estado de descarga fallida ahora se muestra como "Error".
- Diálogo de actualización unificado al sistema de tokens.

---

## [1.0.0] - 2026-08-12

### Añadido
- **Dominio:** Entidades `VideoFormat`, `AudioFormat`, `FormatOption` y enum `DownloadType`.
- **Dominio:** Servicio de dominio `FormatNormalizer` para filtrado estricto de storyboards, MHTML, thumbnails y duplicados.
- **Presentación:** Rediseño completo UX/UI estilo reproductor multimedia oscuro inspirado en aplicaciones modernas (tipo Spotify, fondos oscuros `#121212`, acentos `#1db954`, cero emojis).
- **Presentación:** Selector dinámico de modo `[ VIDEO ]` vs `[ AUDIO ]` en `InicioView`.
- **Presentación:** Análisis de URLs asíncrono en segundo plano (`threading.Thread`) evitando bloqueos de la GUI ("No responde").
- **Infraestructura:** Integración de `"noplaylist": True` y `"socket_timeout": 10` en `BasePlatformAdapter` para prevenir congelamientos con listas/mixes de YouTube.
- **Testing:** 50 pruebas pasadas en pytest para Dominio, Aplicación, Infraestructura, Integración y GUI.

### Corregido
- Eliminación total de formatos basura `storyboard MHTML 0fps` y duplicados en el selector.
- Eliminación de avisos `RuntimeWarning` sobre corrutinas de asyncio no esperadas.
- Solución al error `ModuleNotFoundError: No module named 'src'` al ejecutar `python src/main.py`.
