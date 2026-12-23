# Baja a esta PC el archivo público de SEPA, un archivo por día desde agosto de 2024 (D-89), en
# Documents\SEPA\historico. Son unos 40 GB: sigue donde quedó en cada corrida y no repite los días que
# ya están como zip oficial. No toca el índice: es para probar el método contra el INDEC.
#   sepa_historico.ps1 -EnSegundoPlano   deja una copia bajando, oculta, y vuelve enseguida (la lanza
#                                        subir_sepa.ps1 cada vez que corre la guardia)
#   sepa_historico.ps1 -Minutos 110      baja durante ese tiempo y termina
# Registro en logs\sepa_historico_AAAA-MM.log; resumen en Documents\SEPA\historico\estado.json.
param([int]$Minutos = 110, [switch]$EnSegundoPlano)
$ErrorActionPreference = "Continue"
$Repo = Split-Path -Parent $PSScriptRoot
if (-not (Test-Path "$Repo\.git")) { $Repo = "$env:USERPROFILE\Documents\ipceer" }
Set-Location $Repo
if (-not $env:IPCEER_ARCHIVO) { $env:IPCEER_ARCHIVO = "$env:USERPROFILE\Documents\SEPA" }
$env:PYTHONIOENCODING = "utf-8"

# ya hay otra copia bajando
$otras = @(Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" -ErrorAction SilentlyContinue |
  Where-Object { $_.ProcessId -ne $PID -and $_.CommandLine -like "*sepa_historico.ps1*" -and $_.CommandLine -notlike "*-EnSegundoPlano*" })
if ($otras.Count) { Write-Output "sepa_historico: ya hay una bajada en curso"; exit 0 }

# si ya está completo, alcanza con mirar una vez por día si apareció algo nuevo
$Estado = "$env:IPCEER_ARCHIVO\historico\estado.json"
if (Test-Path $Estado) {
  try {
    $e = Get-Content $Estado -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($e.faltan -eq 0 -and ([datetime]$e.actualizado) -gt (Get-Date).AddHours(-20)) { Write-Output "sepa_historico: completo ($($e.en_historico) días)"; exit 0 }
  } catch {}
}

if ($EnSegundoPlano) {
  Start-Process -FilePath powershell.exe -WindowStyle Hidden -WorkingDirectory $Repo -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`" -Minutos $Minutos"
  Write-Output "sepa_historico: bajada lanzada en segundo plano ($Minutos minutos)"
  exit 0
}

New-Item -ItemType Directory -Force -Path "$Repo\logs" | Out-Null
$Log = "$Repo\logs\sepa_historico_$(Get-Date -Format yyyy-MM).log"
$Py = if (Test-Path "$Repo\.venv\Scripts\python.exe") { "$Repo\.venv\Scripts\python.exe" } else { "python" }
"$(Get-Date -Format s) == inicio ($Minutos minutos)" | Out-File -Append -Encoding utf8 $Log
& $Py -m ipceer.cli archivo-publico --minutos $Minutos 2>&1 | ForEach-Object { "$_" | Out-File -Append -Encoding utf8 $Log }
$salida = $LASTEXITCODE
"$(Get-Date -Format s) == fin (código $salida)" | Out-File -Append -Encoding utf8 $Log
if ($salida -ne 0) {
  $motivo = "ver logs\sepa_historico"
  try { $motivo = (Get-Content $Estado -Raw -Encoding UTF8 | ConvertFrom-Json).motivo } catch {}
  try {
    [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
    $x = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02)
    $t = $x.GetElementsByTagName("text"); $t.Item(0).AppendChild($x.CreateTextNode("IPCEER: se cortó la bajada del SEPA histórico")) | Out-Null
    $t.Item(1).AppendChild($x.CreateTextNode("$motivo")) | Out-Null
    [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("IPCEER").Show([Windows.UI.Notifications.ToastNotification]::new($x))
  } catch {}
}
exit $salida
