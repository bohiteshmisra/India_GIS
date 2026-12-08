# Removes the Windows service. Run as Administrator.
param([string]$ServiceName = "IndiaGISPortal")
$Nssm = Join-Path (Resolve-Path (Join-Path $PSScriptRoot "..")) "tools\nssm.exe"
& $Nssm stop $ServiceName
& $Nssm remove $ServiceName confirm
Write-Host "Service '$ServiceName' removed."
