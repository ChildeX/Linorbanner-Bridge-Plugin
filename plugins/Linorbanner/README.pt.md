# Linorbanner-Bridge-Plugin

Este plugin vincula o reprodutor musical **Liner** aos recursos do **Norbanner** por meio de sincronização mútua, respeitando as licenças de ambos os projetos.

## O que faz
- Lê as configurações de idioma e tema do Norbanner para adaptar seu comportamento e aparência.
- Envia comandos multimídia e de sistema compatíveis para `NorbannerShellControl` via `WM_COPYDATA` (`0x4D55454C`).
- Garante instância única e encerra corretamente quando o Norbanner envia `WM_CLOSE`.
- Permanece inativo quando não há nada para exibir.

## Dados lidos e enviados
- **Lê (somente leitura):**
  - `%APPDATA%\Norbanner\shell.json` (`general.language`)
  - `%LOCALAPPDATA%\Norbanner\look.json` (`dark`, `font`, `rounding`, `colors`)
- **Envia:**
  - Comandos locais `WM_COPYDATA` para `NorbannerShellControl`.
  - Não envia telemetria externa.

## Licença
Distribuído sob a Licença MIT. Os projetos de terceiros (tryliner/desktop e NobodyNot543/Norbanner) permanecem sob suas respectivas licenças.

## Verificação de integridade (SHA-256)
Verifique o executável com o arquivo `SHA256SUMS.txt` anexado à Release no GitHub (ou a assinatura exibida pelo GitHub):

```powershell
Get-FileHash .\liner-bridge.exe -Algorithm SHA256
