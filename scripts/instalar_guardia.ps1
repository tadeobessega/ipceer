# Instala la guardia del IPCEER en esta PC (D-78) y sube ya a GitHub lo de SEPA que falte.
# Uso: clic derecho > "Ejecutar con PowerShell". Anda desde Documentos o desde ipceer\scripts.
$ErrorActionPreference = "Continue"
$Repo = Split-Path -Parent $PSScriptRoot
if (-not (Test-Path "$Repo\.git")) { $Repo = "$env:USERPROFILE\Documents\ipceer" }
New-Item -ItemType Directory -Force -Path "$Repo\logs" | Out-Null
$Log = "$Repo\logs\instalar_guardia_$(Get-Date -Format yyyy-MM-dd_HHmm).log"
function Log($m) { $l = "$(Get-Date -Format s) $m"; $l | Out-File -Append -Encoding utf8 $Log; Write-Host $l }
$usuario = "$env:USERDOMAIN\$env:USERNAME"
$ps = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"

git -C $Repo pull --ff-only origin main 2>&1 | ForEach-Object { Log "   git: $_" }
if (-not (Test-Path "$Repo\scripts\guardia.ps1")) { Log "ERROR: el repo no tiene guardia.ps1 (falló el git pull)"; Read-Host "Enter para cerrar"; exit 1 }

$p = New-ScheduledTaskPrincipal -UserId $usuario -LogonType Interactive -RunLevel Limited
# 1. guardia: cada 2 horas, todo el día, y al iniciar sesión
$acc = New-ScheduledTaskAction -Execute $ps -WorkingDirectory $Repo -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$Repo\scripts\guardia.ps1`""
$tr = @((New-ScheduledTaskTrigger -Once -At (Get-Date).Date.AddMinutes(30) -RepetitionInterval (New-TimeSpan -Hours 2)), (New-ScheduledTaskTrigger -AtLogOn -User $usuario))
$aj = New-ScheduledTaskSettingsSet -StartWhenAvailable -WakeToRun -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 1)
try { Register-ScheduledTask -TaskName "IPCEER guardia" -Action $acc -Trigger $tr -Settings $aj -Principal $p -Description "IPCEER: SEPA a GitHub cada 2 h y relanza la actualización si no terminó" -Force -ErrorAction Stop | Out-Null; Log "IPCEER guardia: cada 2 h y al iniciar sesión" }
catch { Log "ERROR al registrar la guardia: $($_.Exception.Message)" }

# 2. las tareas que quedaron con contraseña guardada (no corren en este equipo), con la sesión del usuario
foreach ($n in "IPCEER verificacion 18 h", "IPCEER control") {
  $t = Get-ScheduledTask -TaskName $n -ErrorAction SilentlyContinue; if (-not $t) { continue }
  $s = $t.Settings; $s.RunOnlyIfNetworkAvailable = $false; $s.StartWhenAvailable = $true
  $s.DisallowStartIfOnBatteries = $false; $s.StopIfGoingOnBatteries = $false
  try { Set-ScheduledTask -TaskName $n -Principal $p -Settings $s -ErrorAction Stop | Out-Null; Log "${n}: con la sesión del usuario" }
  catch { Log "ERROR en ${n}: $($_.Exception.Message)" }
}

# 3. ahora mismo: lo de SEPA que falte, a GitHub (puede tardar unos minutos por zip)
Log "Subiendo a GitHub lo de SEPA que falte..."
& $ps -NoProfile -ExecutionPolicy Bypass -File "$Repo\scripts\subir_sepa.ps1" 2>&1 | ForEach-Object { Log "   $_" }
Get-ScheduledTask -TaskName "IPCEER*" | ForEach-Object { $i = $_ | Get-ScheduledTaskInfo; Log ("   {0,-28} {1,-9} próxima {2}" -f $_.TaskName, $_.State, $i.NextRunTime) }
Log "Listo."
Read-Host "Enter para cerrar"
