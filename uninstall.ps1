# Uninstalls xIRC installed with install.ps1 (current user).
# Usage:  powershell -ExecutionPolicy Bypass -File uninstall.ps1 [-Purge]
#   -Purge  also deletes your settings, chat history, logs and the passwords xIRC saved
#           in the Windows Credential Manager. Without it they are kept.
param([switch]$Purge)
$ErrorActionPreference = "Stop"
$Es = (Get-UICulture).TwoLetterISOLanguageName -eq "es"
function T($en, $es) { if ($Es) { $es } else { $en } }
$Prefix = Join-Path $env:LOCALAPPDATA "xIRC"
$Venv = Join-Path $Prefix "venv"
$Xirc = Join-Path $Venv "Scripts\xirc.exe"

if ($Purge) {
    if (Test-Path $Xirc) {
        & $Xirc --purge          # lists what it deletes and asks for confirmation
        if ($LASTEXITCODE -ne 0) { throw (T "Nothing was uninstalled: the data was not deleted." "No se ha desinstalado nada: los datos no se han borrado.") }
    } else {
        Write-Warning (T "xIRC's environment is missing; delete the folder %LOCALAPPDATA%\xirc yourself, and the 'xirc' entries in the Credential Manager." "Falta el entorno de xIRC; borra tú la carpeta %LOCALAPPDATA%\xirc y las entradas 'xirc' del Administrador de credenciales.")
    }
}
foreach ($dir in @([Environment]::GetFolderPath("Programs"), [Environment]::GetFolderPath("Desktop"))) {
    Remove-Item -Force -ErrorAction SilentlyContinue (Join-Path $dir "xIRC.lnk")
}
Remove-Item -Recurse -Force -ErrorAction SilentlyContinue $Venv
Remove-Item -Force -ErrorAction SilentlyContinue (Join-Path $Prefix "xirc.ico")
if ((Test-Path $Prefix) -and -not (Get-ChildItem $Prefix)) { Remove-Item $Prefix }
if ($Purge) { Write-Host (T "xIRC uninstalled, with your settings, history, logs and saved passwords." "xIRC desinstalado, junto con tu configuración, historial, registros y contraseñas guardadas.") }
else { Write-Host (T "xIRC uninstalled. Your settings and history are kept (use -Purge to delete them)." "xIRC desinstalado. Tu configuración e historial se conservan (usa -Purge para borrarlos).") }
