# Instalador de xIRC para Windows (usuario actual).
# Uso:  powershell -ExecutionPolicy Bypass -File install.ps1
$ErrorActionPreference = "Stop"
$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
$Prefix = Join-Path $env:LOCALAPPDATA "xIRC"
$Venv = Join-Path $Prefix "venv"

$py = Get-Command py -ErrorAction SilentlyContinue
if ($py) { $PythonCmd = @("py", "-3") } else {
    $python = Get-Command python -ErrorAction SilentlyContinue
    if (-not $python) { throw "No se encuentra Python 3.10+. Instálalo desde https://www.python.org/downloads/" }
    $PythonCmd = @("python")
}
& $PythonCmd[0] $PythonCmd[1..9] -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)"
if ($LASTEXITCODE -ne 0) { throw "xIRC necesita Python 3.10 o superior." }

Write-Host "-> Creando entorno en $Venv"
New-Item -ItemType Directory -Force -Path $Prefix | Out-Null
& $PythonCmd[0] $PythonCmd[1..9] -m venv $Venv
$VPy = Join-Path $Venv "Scripts\python.exe"
& $VPy -m pip install --upgrade pip | Out-Null
& $VPy -m pip install -r (Join-Path $Here "requirements.txt")
$Wheel = Get-ChildItem -Path (Join-Path $Here "dist") -Filter "xirc-*.whl" -ErrorAction SilentlyContinue | Select-Object -First 1
if ($Wheel) { & $VPy -m pip install --no-deps --force-reinstall $Wheel.FullName }
else { & $VPy -m pip install --no-deps --force-reinstall $Here }

$Target = Join-Path $Venv "Scripts\xirc-gui.exe"
$Icon = Join-Path $Prefix "xirc.ico"
Copy-Item (Join-Path $Here "packaging\icons\xirc.ico") $Icon -Force
$Shell = New-Object -ComObject WScript.Shell
foreach ($dir in @([Environment]::GetFolderPath("Programs"), [Environment]::GetFolderPath("Desktop"))) {
    $lnk = $Shell.CreateShortcut((Join-Path $dir "xIRC.lnk"))
    $lnk.TargetPath = $Target
    $lnk.WorkingDirectory = $Prefix
    $lnk.Description = "xIRC - cliente IRC"
    $lnk.IconLocation = $Icon
    $lnk.Save()
}
Write-Host ""
Write-Host "xIRC instalado. Abrelo desde el menu Inicio o el escritorio (acceso directo xIRC)."
