# Builds xIRC on Windows: tests + wheel + PyInstaller executable + installer (if Inno Setup is installed)
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
$env:QT_QPA_PLATFORM = "offscreen"
python -m pip install -r requirements-dev.txt
python -m pytest -q
Remove-Item -Recurse -Force build, dist -ErrorAction SilentlyContinue
# shown in Help → What's new (English, plus the Spanish copy)
Copy-Item CHANGELOG.md src/xirc/resources/CHANGELOG.md
Copy-Item CHANGELOG.es.md src/xirc/resources/CHANGELOG.es.md
python -m pip wheel --no-deps -w dist .
Remove-Item Env:QT_QPA_PLATFORM
python -m PyInstaller --noconfirm packaging/pyinstaller/xirc.spec
$iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
if (Test-Path $iscc) { & $iscc packaging/windows/xirc.iss } else { Write-Host "Inno Setup not found: the .exe installer is skipped" }
