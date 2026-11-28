# Guardia del IPCEER (D-78). Tarea de Windows "IPCEER guardia", cada 2 horas, todo el día.
# Es el fail-safe de SEPA: corto, independiente de la actualización larga (tiendas en línea, cálculo),
# y no depende de Claude.
#   - Si la actualización diaria está corriendo: solo sube a GitHub lo de SEPA que ya bajó.
#   - Si no está corriendo: baja de SEPA los días que falten, los procesa y los sube a GitHub.
#   - Si la última actualización completa terminó hace más de 20 h (o nunca terminó), la relanza.
#   - Deja una línea en logs\guardia.csv y, si algo falla, un aviso de Windows.
$ErrorActionPreference = "Continue"
$Repo = Split-Path -Parent $PSScriptRoot
if (-not (Test-Path "$Repo\.git")) { $Repo = "$env:USERPROFILE\Documents\ipceer" }
Set-Location $Repo
New-Item -ItemType Directory -Force -Path "$Repo\logs" | Out-Null
$Log = "$Repo\logs\guardia_$(Get-Date -Format yyyy-MM).log"
function Log($m) { "$(Get-Date -Format s) $m" | Out-File -Append -Encoding utf8 $Log }
$Py = if (Test-Path "$Repo\.venv\Scripts\python.exe") { "$Repo\.venv\Scripts\python.exe" } else { "python" }
$t0 = Get-Date; $res = @()

# ¿hay una actualización corriendo?
$corriendo = @(Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" -ErrorAction SilentlyContinue |
  Where-Object { $_.CommandLine -like "*actualizar_todo.ps1*" }).Count -gt 0
Log "== guardia (actualización corriendo: $corriendo)"

if (-not $corriendo) {
  git -C $Repo pull --ff-only origin main 2>&1 | Out-File -Append -Encoding utf8 $Log
  & $Py -m ipceer.cli descargar 2>&1 | Out-File -Append -Encoding utf8 $Log
  $res += "descarga:" + $(if ($LASTEXITCODE -eq 0) { "ok" } else { "error" })
  & $Py -m ipceer.cli procesar 2>&1 | Out-File -Append -Encoding utf8 $Log
  $res += "procesamiento:" + $(if ($LASTEXITCODE -eq 0) { "ok" } else { "error" })
}
& powershell -NoProfile -ExecutionPolicy Bypass -File "$Repo\scripts\subir_sepa.ps1" 2>&1 | Out-File -Append -Encoding utf8 $Log
$res += "subida:" + $(if ($LASTEXITCODE -eq 0) { "ok" } else { "error" })

# ¿la actualización completa terminó en las últimas 20 h?
if (-not $corriendo) {
  $ultima = $null
  if (Test-Path "$Repo\logs\corridas.csv") {
    $ultima = Import-Csv "$Repo\logs\corridas.csv" -ErrorAction SilentlyContinue | Where-Object { $_.fin } |
      ForEach-Object { [datetime]$_.fin } | Sort-Object | Select-Object -Last 1
  }
  if (-not $ultima -or $ultima -lt (Get-Date).AddHours(-20)) {
    Start-ScheduledTask -TaskName "IPCEER diario" -ErrorAction SilentlyContinue
    $res += "actualizacion:relanzada (última terminada: $(if ($ultima) { $ultima.ToString('s') } else { 'nunca' }))"
  }
}

$linea = "$($t0.ToString('s')),$([int]((Get-Date) - $t0).TotalSeconds),$corriendo,$($res -join ' ')"
if (-not (Test-Path "$Repo\logs\guardia.csv")) { "inicio,segundos,actualizacion_corriendo,resultado" | Out-File -Encoding utf8 "$Repo\logs\guardia.csv" }
$linea | Out-File -Append -Encoding utf8 "$Repo\logs\guardia.csv"
Log "   $($res -join ' | ')"
if ($res -match "error") {
  try {
    [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
    $x = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02)
    $t = $x.GetElementsByTagName("text"); $t.Item(0).AppendChild($x.CreateTextNode("IPCEER: falló la guardia")) | Out-Null
    $t.Item(1).AppendChild($x.CreateTextNode(($res -join " | "))) | Out-Null
    [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("IPCEER").Show([Windows.UI.Notifications.ToastNotification]::new($x))
  } catch {}
}
