param([string]$Output = ".\inventory-private")
$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Path $Output -Force | Out-Null
Get-PnpDevice -PresentOnly | Select-Object Class,FriendlyName,InstanceId,Status | ConvertTo-Json -Depth 4 | Set-Content -Encoding UTF8 (Join-Path $Output "pnp.json")
Get-CimInstance Win32_SerialPort | Select-Object DeviceID,Name,PNPDeviceID | ConvertTo-Json -Depth 4 | Set-Content -Encoding UTF8 (Join-Path $Output "serial.json")
Get-CimInstance Win32_SerialPort | Format-Table DeviceID,Name,PNPDeviceID
Write-Host "Private inventory only. No reset, flash, port open or authorization inferred."
