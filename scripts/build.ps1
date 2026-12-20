# Compila xIRC en Windows: pruebas + wheel + ejecutable PyInstaller + instalador (si Inno Setup está instalado)
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
$env:QT_QPA_PLATFORM = "offscreen"
python -m pip install -r requirements-dev.txt
python -m pytest -q
Remove-Item -Recurse -Force build, dist -ErrorAction SilentlyContinue
python -m pip wheel --no-deps -w dist .
Remove-Item Env:QT_QPA_PLATFORM
python -m PyInstaller --noconfirm packaging/pyinstaller/xirc.spec
$iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
if (Test-Path $iscc) { & $iscc packaging/windows/xirc.iss } else { Write-Host "Inno Setup no encontrado: se omite el instalador .exe" }
