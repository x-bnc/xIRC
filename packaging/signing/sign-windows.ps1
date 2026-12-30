# Authenticode signature for the Windows files of xIRC (release.yml runs it; it also works by hand).
#   sign-windows.ps1 FILE...       signs and verifies each file
# Credentials come only from environment variables (GitHub secrets), never from the repository:
#   WINDOWS_CERT_PFX_BASE64   the code-signing certificate (.pfx) in base64
#   WINDOWS_CERT_PASSWORD     its password
#   WINDOWS_TIMESTAMP_URL     optional, RFC 3161 timestamp server (default: DigiCert)
# Without a certificate it signs nothing and says so: the files stay as built (unsigned), nothing fails.
# With a certificate, any error stops the release: a half-signed release is never published.
[CmdletBinding()]
param([Parameter(Mandatory, ValueFromRemainingArguments)][string[]]$Files)
$ErrorActionPreference = "Stop"

if (-not $env:WINDOWS_CERT_PFX_BASE64) {
    Write-Host "::notice::No Windows code-signing certificate (secret WINDOWS_CERT_PFX_BASE64): the files are not signed."
    exit 0
}
if (-not $env:WINDOWS_CERT_PASSWORD) { throw "WINDOWS_CERT_PFX_BASE64 is set but WINDOWS_CERT_PASSWORD is missing" }

$signtool = Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\bin\*\x64\signtool.exe" -ErrorAction SilentlyContinue |
    Sort-Object FullName -Descending | Select-Object -First 1
if (-not $signtool) { throw "signtool.exe not found (Windows SDK)" }
$timestamp = if ($env:WINDOWS_TIMESTAMP_URL) { $env:WINDOWS_TIMESTAMP_URL } else { "http://timestamp.digicert.com" }

$pfx = Join-Path $env:RUNNER_TEMP "xirc-signing.pfx"
try {
    [IO.File]::WriteAllBytes($pfx, [Convert]::FromBase64String($env:WINDOWS_CERT_PFX_BASE64))
    foreach ($f in $Files) {
        # the password goes as an argument to signtool only; it is never printed
        & $signtool.FullName sign /fd SHA256 /td SHA256 /tr $timestamp /f $pfx /p $env:WINDOWS_CERT_PASSWORD `
            /d "xIRC" /du "https://irc.xbnc.org" $f | Out-Host
        if ($LASTEXITCODE -ne 0) { throw "signtool could not sign $f" }
        & $signtool.FullName verify /pa /q $f | Out-Host
        if ($LASTEXITCODE -ne 0) { throw "the signature of $f does not verify" }
        Write-Host "Signed and verified: $f"
    }
} finally {
    Remove-Item -Force $pfx -ErrorAction SilentlyContinue
}
