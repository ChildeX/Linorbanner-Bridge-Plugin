# Changelog

## [0.1.0] - 2026-12-29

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