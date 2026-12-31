# Changelog

## [0.1.0] - Linorbanner v0.1.0 (LB_0.1.0) 2026-12-29 

### Added
- Base inicial del plugin **Linorbanner-Bridge-Plugin** (`plugins/liner-bridge/Cargo.toml` y `plugins/liner-bridge/src/main.rs`) en Rust para Windows x64.
- Mutex de instancia única (`Local\NorbannerLinerBridgeSingleton`) y cierre limpio ante `WM_CLOSE`.
- Lectura en solo lectura de `%APPDATA%\Norbanner\shell.json` (`general.language`) y `%LOCALAPPDATA%\Norbanner\look.json` (`dark`, `font`, `rounding`).
- Envío de comandos locales `WM_COPYDATA` hacia `NorbannerShellControl` con identificador `0x4D55454C` (límite de 4096 bytes UTF-8).
- Documentación del plugin en `plugins/liner-bridge/README.md`, `README.es.md`, `README.fr.md` y `README.pt.md`, más `README.md`, `LICENSE` (MIT) y `.gitignore` en la raíz.
- Workflows de GitHub Actions: `.github/workflows/watch-upstreams.yml` (vigilancia de `tryliner/desktop` y `NobodyNot543/Norbanner`) y `.github/workflows/release-liner-bridge.yml` (compilación Windows x64, `SHA256SUMS.txt` y publicación en Releases).
- Scripts auxiliares en Windows: `publish-plugin-release.bat` y `norbanner-bridge-maint.bat`.

### Fixed
- Corregido el fallo de validación en GitHub Actions (`No event triggers defined in 'on'`) al completar el contenido de ambos archivos `.yml` en `.github/workflows/`[cite: 2, 3].

## [0.1.01] - Linorbanner v0.1.01 (LB_0.1.01) 2026-12-29

### Cambiado
- Renombrado del plugin a linorbanner: Se actualizó el proyecto bajo `plugins/linorbanner/` y el prefijo de logs a [linorbanner] en `src/main.rs.`
- plugins/linorbanner/Cargo.toml: Se configuró el paquete como linorbanner con windows = "0.101.0" y las features `Win32_Foundation, Win32_Graphics_Gdi, Win32_Security, Win32_System_DataExchange, Win32_System_LibraryLoader, Win32_System_Threading y Win32_UI_WindowsAndMessaging.`
 - En `send_copydata_command`, se ajustó `FindWindowW` para validar `Result` y `target.is_invalid()`, se casteó `LPARAM` a `(&cds as *const COPYDATASTRUCT) as isize` y se pasó `Some(&mut result as *mut usize)`en `SendMessageTimeoutW.`
 - En main, se actualizó el manejo de `CreateMutexW` y se agregó la validación de `RegisterClassW(&wc) == 0` con cierre del `HANDLE` del mutex antes de `CreateWindowExW.`
 - Workflow de release (LB_*): Se actualizó el pipeline para compilar desde `plugins/linorbanner`, empaquetar `linorbanner.exe` junto a `SHA256SUMS.txt` y usar `actions/checkout@v6` con `softprops/action-gh-release@v3.`

### En github/workflows/watch-upstreams.yml:
  -  Se añadió `GH_REPO: ${{ github.repository }}` y el parámetro `--repo` en gh issue list y gh issue create.

 ### En plugins/linorbanner/src/main.rs:
- Se adaptaron las importaciones de Win32 (`COPYDATASTRUCT` desde `DataExchange`,`SendMessageTimeoutW`, `SMTO_ABORTIFHUNG` y` WM_COPYDATA` desde `WindowsAndMessaging`).
- En `send_copydata_command`, se ajustó `FindWindowW` para validar `Result` y `target.is_invalid()`, se casteó LPARAM a (&cds as *const COPYDATASTRUCT) as isize y se pasó Some(&mut result as *mut usize) en SendMessageTimeoutW.

### Corregido
 - Error fatal: not a git repository en `watch-upstreams.yml` al ejecutar gh issue sin un paso de checkout.
  - Validación y cierre limpio del HANDLE del mutex en caso de fallo al registrar la clase de ventana o crear la ventana.
 - Bloques sueltos de `SendMessageTimeoutW` y` RegisterClassW `fuera de alcance en `main().`

##  [0.1.1] - Linorbanner v0.1.1 (LB_0.1.1) 2026-12-29

 ### Cambiado
- Versión del paquete actualizada a `0.1.1` en `plugins/linorbanner/Cargo.toml` y versiones de serde `/ serde_json `normalizadas a `1.0` (SemVer válido).
- Rutas del workflow` .github/workflows/release-linorbanner.yml` normalizadas a `plugins/linorbanne`r (corrigiendo la capitalización` plugins/Linorbanner`).

### Corregido
- Alineación del tag` LB_0.1.1` sobre el commit de main que contiene `plugins/linorbanner`, evitando el fallo `Win32Exception 267 `por directorio inexistente al iniciar pwsh.exe.
- Mantenimiento de constantes y clases en` src/main.rs (Local\LinorbannerSingleton, inorbannerWindow Linorbanner)` y `SendMessageTimeoutW` compatible con` windows 0.101.0..`

## [0.1.2] - Linorbanner v0.1.2 (LB_0.1.2) 2026-12-29

 ### Añadido
- En ` src/protocol.rs`: contrato tipado de mensajes IPC (BridgeMessage) con COPYDATA_MAGIC (0x4D55454C), límite de payload (4096 bytes) y serialización JSON vía serde_json.
- En `src/config.rs`: carga tipada de `shell.json (%APPDATA%\Norbanner)` y` look.json (%LOCALAPPDATA%\Norbanner)`, además de creación automática de `%LOCALAPPDATA%\Linorbanner\cache.`
- En `src/norbanner_ipc.rs`: envío bidireccional por `WM_COPYDATA (send_message, send_with_retry) `y validación/decodificación segura de payloads entrantes` (parse_copydata).`
- En `src/smtc_bridge.rs`: observador en segundo plano `(SmtcWatcher)` para leer reproducción activa - - - desde Windows `SMTC` y despachar comandos de control (play, pause, next, prev).

### Changed
- En `src/main.rs`: refactorizado para delegar configuración, `IPC` y `SMTC` a sus módulos, manteniendo el mutex `Local\LinorbannerSingleton`, la clase LinorbannerWindow y el envío inicial de` BridgeReady` + `ConfigSnapshot.`
- En Cargo.toml: habilitadas las features Foundation y `Media_Control` en windows `0.101.0 `para el puente `SMTC.`

### Fixed
- Compatibilidad con` BridgeMessage` (pattern matching sobre variantes del enum) y espera asíncrona en `smtc_bridge.rs.`
- Conversión de `HSTRING` mediante `to_os_string().to_string_lossy().into_owned()` y lectura de `TimeSpan.duration` en windows` 0.101.0`.

## [0.1.3] - Linorbaner v0.1.3 (LB_0.1.3) 2026-12-30

### Added
- En `src/lyrics_client.rs:` estructuras `LyricLine` y `CachedLyrics`, caché local por `artista/título en cache_dir, parser LRC (parse_lrc)` y selección de línea activa `(active_line).`

### Changed
- En `src/main.rs:` registrado el módulo `lyrics_client` `(mod lyrics_client;)` manteniendo intactos el ciclo` IPC y SmtcWatcher.

## [0.1.4] - Linorbaneer v0.1.4 (LB_0.1.4)2026-12-31

### Added
- `src/equalizer_bridge.rs`: estructura `EqualizerFrame` y motor `EqualizerEngine` con suavizado temporal de bandas y cálculo de pico sincronizado con el estado de reproducción.

### Changed
- `src/main.rs`: registrado el módulo `equalizer_bridge` (`mod equalizer_bridge;`) dentro del pipeline modular.`