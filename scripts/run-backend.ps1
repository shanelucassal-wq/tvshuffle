# Start the TVShuffle backend on a Windows PC so TVs on the home network can reach it.
# First run: installs dependencies into backend\.venv. Requires Python 3.12+ from python.org.
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..\backend")
if (-not (Test-Path ".venv")) {
    py -3 -m venv .venv
    .\.venv\Scripts\python -m pip install --upgrade pip
    .\.venv\Scripts\python -m pip install -e .
}
$ip = (Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -notlike "127.*" -and $_.PrefixOrigin -ne "WellKnown" } | Select-Object -First 1).IPAddress
Write-Host ""
Write-Host "TVShuffle server starting."
Write-Host "  Admin page:        http://localhost:8000/admin"
Write-Host "  Address for TVs:   $($ip):8000"
Write-Host "Windows may ask to allow Python through the firewall; allow it on Private networks."
Write-Host ""
.\.venv\Scripts\python -m app --host 0.0.0.0 --port 8000
