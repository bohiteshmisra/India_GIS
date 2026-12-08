<#
  Installs the portal as a Windows service ("IndiaGISPortal") using NSSM, so it starts
  with Windows and restarts on failure.  Run in an elevated PowerShell:

    Set-ExecutionPolicy -Scope Process Bypass
    .\windows\install_service.ps1                 # default port from .env
    .\windows\install_service.ps1 -OpenFirewall   # also open the port in Windows Firewall

  NSSM (https://nssm.cc) is downloaded to .\tools if not already present. If the server
  has no internet access, copy nssm.exe (win64) to .\tools\nssm.exe manually.
#>
param(
  [string]$ServiceName = "IndiaGISPortal",
  [switch]$OpenFirewall
)
$ErrorActionPreference = "Stop"
$Root = Resolve-Path (Join-Path $PSScriptRoot "..")
$Python = Join-Path $Root ".venv\Scripts\python.exe"
$Tools = Join-Path $Root "tools"
$Nssm = Join-Path $Tools "nssm.exe"
$Logs = Join-Path $Root "logs"

if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)) { throw "Run this script as Administrator." }
if (-not (Test-Path $Python)) { throw "Virtual environment missing - run windows\install.bat first." }
New-Item -ItemType Directory -Force -Path $Tools, $Logs | Out-Null

if (-not (Test-Path $Nssm)) {
  Write-Host "Downloading NSSM..."
  $zip = Join-Path $env:TEMP "nssm.zip"
  Invoke-WebRequest "https://nssm.cc/release/nssm-2.24.zip" -OutFile $zip
  Expand-Archive $zip -DestinationPath $env:TEMP -Force
  Copy-Item (Join-Path $env:TEMP "nssm-2.24\win64\nssm.exe") $Nssm
}

# read port from .env (default 8080)
$Port = 8080
$envFile = Join-Path $Root ".env"
if (Test-Path $envFile) {
  $line = Select-String -Path $envFile -Pattern '^\s*PORT\s*=\s*(\d+)' | Select-Object -First 1
  if ($line) { $Port = [int]$line.Matches[0].Groups[1].Value }
}

if (Get-Service $ServiceName -ErrorAction SilentlyContinue) {
  Write-Host "Service exists - updating configuration"
  & $Nssm stop $ServiceName | Out-Null
} else {
  & $Nssm install $ServiceName $Python "run.py"
}
& $Nssm set $ServiceName AppDirectory $Root
& $Nssm set $ServiceName AppParameters "run.py"
& $Nssm set $ServiceName DisplayName "India GIS Data Portal"
& $Nssm set $ServiceName Description "GIS portal for crop, rainfall, weather and population data (FastAPI)"
& $Nssm set $ServiceName Start SERVICE_AUTO_START
& $Nssm set $ServiceName AppStdout (Join-Path $Logs "service.out.log")
& $Nssm set $ServiceName AppStderr (Join-Path $Logs "service.err.log")
& $Nssm set $ServiceName AppRotateFiles 1
& $Nssm set $ServiceName AppRotateBytes 10485760
& $Nssm set $ServiceName AppExit Default Restart
& $Nssm start $ServiceName

if ($OpenFirewall) {
  if (-not (Get-NetFirewallRule -DisplayName "India GIS Portal $Port" -ErrorAction SilentlyContinue)) {
    New-NetFirewallRule -DisplayName "India GIS Portal $Port" -Direction Inbound -Protocol TCP -LocalPort $Port -Action Allow | Out-Null
  }
}
Write-Host "Service '$ServiceName' running on http://localhost:$Port  (logs in $Logs)"
