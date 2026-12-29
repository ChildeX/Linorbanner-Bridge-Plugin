# Linorbanner-Bridge-Plugin

Ce plugin relie le lecteur musical **Liner** aux fonctionnalités de **Norbanner** grâce à une synchronisation mutuelle, tout en respectant les licences des deux projets.

## Fonctionnalités
- Lit la langue et le thème de Norbanner pour adapter son comportement et son apparence.
- Envoie des commandes multimédias et système compatibles à `NorbannerShellControl` via `WM_COPYDATA` (`0x4D55454C`).
- Gère l'instance unique et se ferme proprement lorsque Norbanner envoie `WM_CLOSE`.
- Reste inactif lorsqu'il n'y a rien à afficher.

## Données lues et envoyées
- **Lit (lecture seule) :**
  - `%APPDATA%\Norbanner\shell.json` (`general.language`)
  - `%LOCALAPPDATA%\Norbanner\look.json` (`dark`, `font`, `rounding`, `colors`)
- **Envoie :**
  - Commandes locales `WM_COPYDATA` vers `NorbannerShellControl`.
  - Aucune télémétrie externe n'est envoyée.

  ## Licence
Distribué sous licence MIT. Les projets tiers (tryliner/desktop et NobodyNot543/Norbanner) restent soumis à leurs licences respectives.

## Vérification d'intégrité (SHA-256)
Vérifiez le binaire publié avec le fichier `SHA256SUMS.txt` fourni dans la Release GitHub (ou l'empreinte affichée par GitHub) :

```powershell
Get-FileHash .\liner-bridge.exe -Algorithm SHA256
