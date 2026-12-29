# Linorbanner-Bridge-Plugin

Este plugin consiste en vincular el reproductor musical de **Liner** junto a las funciones de **Norbanner**, todo basado en vinculación y sincronización mutua entre sí, respetando ambas licencias.

## Qué hace
- Lee la configuración de idioma y tema de Norbanner para adaptar su comportamiento y apariencia.
- Envía órdenes multimedia y de sistema compatibles a `NorbannerShellControl` mediante `WM_COPYDATA` (`0x4D55454C`).
- Permite una sola instancia abierta y se cierra limpiamente cuando Norbanner envía `WM_CLOSE`.
- Permanece inactivo cuando no hay nada que mostrar.

## Qué datos lee y envía
- **Lee (solo lectura):**
  - `%APPDATA%\Norbanner\shell.json` (`general.language`)
  - `%LOCALAPPDATA%\Norbanner\look.json` (`dark`, `font`, `rounding`, `colors`)
- **Envía:**
  - Comandos locales `WM_COPYDATA` hacia `NorbannerShellControl`.
  - No envía telemetría externa.

  ## Licencia
Se distribuye bajo la Licencia MIT. Los proyectos de terceros (tryliner/desktop y NobodyNot543/Norbanner) conservan sus propias licencias.

## Verificación de integridad (SHA-256)
Verifica el ejecutable con el archivo `SHA256SUMS.txt` incluido en el Release de GitHub (o la huella que muestra GitHub):

```powershell
Get-FileHash .\liner-bridge.exe -Algorithm SHA256
