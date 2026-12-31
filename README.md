# Linorbanner-Bridge-Plugin

This plugin links the **Liner** music player with **Norbanner** features through mutual synchronization, respecting the licenses of both projects.

## What it does
- Reads Norbanner language and theme settings to adapt its behavior and appearance.
- Sends compatible media and shell commands to `NorbannerShellControl` using `WM_COPYDATA` (`0x4D55454C`).
- Supports single-instance startup and closes cleanly when Norbanner sends `WM_CLOSE`.
- Stays idle when there is nothing to display.


## Data read and sent
- **Reads (read-only):**
  - `%APPDATA%\Norbanner\shell.json` (`general.language`)
  - `%LOCALAPPDATA%\Norbanner\look.json` (`dark`, `font`, `rounding`, `colors`)
- **Sends:**
  - Local `WM_COPYDATA` commands to `NorbannerShellControl`.
  - No external telemetry is sent.

## License
Distributed under the MIT License. Third-party projects (tryliner/desktop and NobodyNot543/Norbanner) remain under their respective licenses.

## Integrity verification (SHA-256)
Verify the release binary against the `SHA256SUMS.txt` file attached to the GitHub Release (or the digest shown by GitHub):

xd (testing version")

```powershell
Get-FileHash .\liner-bridge.exe -Algorithm SHA256
 


 