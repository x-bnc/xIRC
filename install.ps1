# xIRC installer for Windows (current user).
# Usage:  powershell -ExecutionPolicy Bypass -File install.ps1 [-Verbose]
# Shows one progress bar; pip's output goes to %LOCALAPPDATA%\xIRC\install.log, shown when a step fails.
# -Verbose shows everything instead.
# Messages are in Spanish when Windows is in Spanish, in English otherwise.
[CmdletBinding()] param()
$ErrorActionPreference = "Stop"
$ShowAll = $PSBoundParameters.ContainsKey("Verbose")
$Es = (Get-UICulture).TwoLetterISOLanguageName -eq "es"
function T($en, $es) { if ($Es) { $es } else { $en } }
$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
$Prefix = Join-Path $env:LOCALAPPDATA "xIRC"
$Venv = Join-Path $Prefix "venv"

$py = Get-Command py -ErrorAction SilentlyContinue
if ($py) { $PythonCmd = @("py", "-3") } else {
    $python = Get-Command python -ErrorAction SilentlyContinue
    if (-not $python) { throw (T "Python 3.10+ not found. Install it from https://www.python.org/downloads/" "No se encuentra Python 3.10+. Instalalo desde https://www.python.org/downloads/") }
    $PythonCmd = @("python")
}
& $PythonCmd[0] $PythonCmd[1..9] -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)"
if ($LASTEXITCODE -ne 0) { throw (T "xIRC needs Python 3.10 or later." "xIRC necesita Python 3.10 o superior.") }

New-Item -ItemType Directory -Force -Path $Prefix | Out-Null
$Log = Join-Path $Prefix "install.log"
Set-Content -Path $Log -Value "" -Encoding UTF8
$Title = (T "Installing xIRC" "Instalando xIRC")

function Quote($a) { if ($a -match '[\s"]') { '"' + ($a -replace '"', '\"') + '"' } else { $a } }

# Step FROM TO "label" exe args...: runs the command with its output in the log, moving the bar from FROM to TO
function Step($from, $to, $label, $exe, [string[]]$arguments, [int]$expected = 0) {
    Add-Content -Path $Log -Value "`n== $label"
    if ($ShowAll) {
        Write-Host "-> $label"
        & $exe @arguments 2>&1 | Tee-Object -FilePath $Log -Append
        $code = $LASTEXITCODE
    } else {
        $out = "$Log.out"; $err = "$Log.err"
        $p = Start-Process -FilePath $exe -ArgumentList (($arguments | ForEach-Object { Quote $_ }) -join " ") `
            -NoNewWindow -PassThru -RedirectStandardOutput $out -RedirectStandardError $err
        $pct = $from
        while (-not $p.HasExited) {
            if ($expected -gt 0 -and (Test-Path $out)) {        # pip: advance with each package it fetches
                $got = @(Select-String -Path $out -Pattern '^Collecting ' -ErrorAction SilentlyContinue).Count
                $est = [Math]::Max($expected, $got + 1)
                $pct = $from + [int](($to - $from) * $got * 0.9 / $est)
                if (Select-String -Path $out -Pattern '^Installing collected packages' -Quiet -ErrorAction SilentlyContinue) {
                    $pct = $to - [int](($to - $from) / 10)
                }
            }
            Write-Progress -Activity $Title -Status "$label ($pct%)" -PercentComplete $pct
            Start-Sleep -Milliseconds 200
        }
        $p.WaitForExit()
        $code = $p.ExitCode
        foreach ($f in @($out, $err)) {
            if (Test-Path $f) { Get-Content $f | Add-Content -Path $Log; Remove-Item $f -Force }
        }
    }
    if ($code -ne 0) {
        Write-Progress -Activity $Title -Completed
        Write-Host (T "Failed: $label (exit code $code). Last lines of $Log`:" "Ha fallado: $label (codigo $code). Ultimas lineas de $Log`:") -ForegroundColor Red
        Get-Content $Log -Tail 20 | Write-Host
        exit $code
    }
    Write-Progress -Activity $Title -Status "$label ($to%)" -PercentComplete $to
}

$Py = @($PythonCmd | Select-Object -Skip 1)
$VPy = Join-Path $Venv "Scripts\python.exe"
$Pip = @("-m", "pip", "--disable-pip-version-check", "--no-color", "install", "--progress-bar", "off")
Step 0 8 (T "Creating the environment" "Creando el entorno") $PythonCmd[0] ($Py + @("-m", "venv", $Venv))
Step 8 14 (T "Updating pip" "Actualizando pip") $VPy ($Pip + @("--upgrade", "pip"))
$Req = Join-Path $Here "requirements.txt"
$Expected = 3 * @(Get-Content $Req | Where-Object { $_ -match '^[A-Za-z]' }).Count
Step 14 82 (T "Installing dependencies" "Instalando dependencias") $VPy ($Pip + @("-r", $Req)) $Expected
$Wheel = Get-ChildItem -Path (Join-Path $Here "dist") -Filter "xirc-*.whl" -ErrorAction SilentlyContinue | Select-Object -First 1
$Source = if ($Wheel) { $Wheel.FullName } else { $Here }
Step 82 90 (T "Installing xIRC" "Instalando xIRC") $VPy ($Pip + @("--no-deps", "--force-reinstall", $Source))
Write-Progress -Activity $Title -Status (T "Creating the shortcuts (92%)" "Creando los accesos directos (92%)") -PercentComplete 92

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
Write-Progress -Activity $Title -Completed
Write-Host ""
Write-Host (T "xIRC installed. Open it from the Start menu or the desktop (xIRC shortcut)." "xIRC instalado. Abrelo desde el menu Inicio o el escritorio (acceso directo xIRC).")
