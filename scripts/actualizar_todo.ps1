# Actualiza el IPCEER con todo lo nuevo y lo corre completo en esta PC.
#
# Uso (en PowerShell):
#   powershell -NoProfile -ExecutionPolicy Bypass -File "$env:USERPROFILE\Documents\ipceer\scripts\actualizar_todo.ps1"
#
# Hace, en orden (cada paso sigue aunque falle el anterior; todo queda en logs\actualizar_<fecha>.log):
#   1. trae el código nuevo si hay un paquete ipceer-*.bundle en la carpeta del repo (y git está instalado);
#   2. instala o actualiza las dependencias de Python (fastexcel para la CBA del INDEC, shapely para el mapa);
#   3. baja las series del INDEC (IPC y canasta básica alimentaria y total);
#   4. combustibles: límites de provincias y departamentos (Georef), precios y volúmenes por estación
#      (Secretaría de Energía, ~140 MB), copia diaria de "Precios en surtidor" y procesamiento;
#   5. SEPA: baja los días publicados que falten y los procesa;
#   6. nombres de las cadenas (desde los últimos zips);
#   7. reconsolida semanas y meses (reclasifica todo con las reglas nuevas), salvo que esté corriendo
#      la base histórica: en ese caso solo consolida lo que falta;
#   8. calcula índices, rotación, cadenas, regiones, CBA, combustibles, validación e hilo;
#   9. arma el tablero (sitio\index.html) y deja un resumen en resultados\estado.json;
#  10. backup de todos los repos de GitHub en OneDrive (scripts\backup_repos.ps1, una vez por día).

param(
  [string]$Archivo = "$env:USERPROFILE\Documents\SEPA"
)

$Repo = Split-Path -Parent $PSScriptRoot
Set-Location $Repo
New-Item -ItemType Directory -Force -Path "$Repo\logs", $Archivo | Out-Null
$Log = "$Repo\logs\actualizar_$(Get-Date -Format yyyy-MM-dd_HHmm).log"
function Log($m) { $l = "$(Get-Date -Format s) $m"; $l | Out-File -Append -Encoding utf8 $Log; Write-Host $l }
function AlLog { process { "$_" | Out-File -Append -Encoding utf8 $Log } }
$env:IPCEER_ARCHIVO = $Archivo
$env:PYTHONIOENCODING = "utf-8"
$Python = "$Repo\.venv\Scripts\python.exe"
$Pasos = [ordered]@{}

function Paso($nombre, [scriptblock]$bloque) {
  Log ">> $nombre"
  $t0 = Get-Date
  try {
    & $bloque
    $ok = ($LASTEXITCODE -eq 0 -or $LASTEXITCODE -eq $null)
  } catch {
    "$_" | AlLog
    $ok = $false
  }
  $seg = [int]((Get-Date) - $t0).TotalSeconds
  $Pasos[$nombre] = $(if ($ok) { "ok ($seg s)" } else { "con errores ($seg s), ver log" })
  Log "   $($Pasos[$nombre])"
}
function Ipceer { & $Python -m ipceer.cli @args 2>&1 | AlLog }
# Igual que Ipceer pero con tope de minutos: si se pasa (el cálculo se quedó sin memoria y quedó colgado
# horas en las dos PC), se corta, queda "con errores" y la corrida sigue con lo demás
function IpceerConTope([int]$minutos) {
  $sal = Join-Path $env:TEMP "ipceer_paso_$PID.txt"
  $p = Start-Process -FilePath $Python -ArgumentList (@("-m", "ipceer.cli") + $args) -WorkingDirectory $Repo -NoNewWindow -PassThru -RedirectStandardOutput $sal -RedirectStandardError "$sal.err"
  $termino = $p.WaitForExit($minutos * 60000)
  if (-not $termino) {
    Get-CimInstance Win32_Process -Filter "ParentProcessId=$($p.Id)" -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
  }
  foreach ($f in @($sal, "$sal.err")) { if (Test-Path $f) { Get-Content $f | AlLog; Remove-Item $f -ErrorAction SilentlyContinue } }
  if (-not $termino) { throw "se cortó: pasó el tope de $minutos minutos" }
  $global:LASTEXITCODE = $p.ExitCode
}

# Registro de corridas: una línea por corrida en logs\corridas.csv (inicio, fin, origen, resultado).
# Sirve para ver cuándo corrió, cuándo no, y qué paso falló. Lo usa la verificación de las 18 h.
$Corridas = "$Repo\logs\corridas.csv"
$Inicio = Get-Date
$Origen = if ($env:IPCEER_ORIGEN) { $env:IPCEER_ORIGEN } elseif ([Environment]::UserInteractive -and $Host.Name -eq "ConsoleHost" -and [Environment]::GetCommandLineArgs() -notcontains "-WindowStyle") { "manual" } else { "tarea" }
if (-not (Test-Path $Corridas)) { "inicio,fin,origen,resultado,pasos_con_errores,log" | Out-File -Encoding utf8 $Corridas }
function Cerrar($resultado, $fallidos) {
  "$($Inicio.ToString('s')),$((Get-Date).ToString('s')),$Origen,$resultado,$($fallidos -join ' | '),$(Split-Path -Leaf $Log)" | Out-File -Append -Encoding utf8 $Corridas
}
# si la corrida se corta (se apaga la PC, se cierra la sesión, error no previsto) igual queda anotado
trap { "$_" | AlLog; Cerrar "cortada: $($_.Exception.Message -replace '[,\r\n]',' ')" @(); break }
"$($Inicio.ToString('s')),,$Origen,en curso,,$(Split-Path -Leaf $Log)" | Out-File -Encoding utf8 "$Repo\logs\corrida_en_curso.csv"

Log "Inicio ($Origen). Repo: $Repo. Archivo SEPA: $Archivo"

# 1. código nuevo: primero desde GitHub (tadeobessega/ipceer); si no, desde un paquete .bundle
$conGit = [bool](Get-Command git -ErrorAction SilentlyContinue)
if ($conGit -and ((git remote get-url origin 2>$null) -match "tadeobessega/ipceer")) {
  $antes = (Get-FileHash $PSCommandPath).Hash
  Paso "Código nuevo (GitHub)" { git pull --ff-only origin main 2>&1 | AlLog }
  # si este mismo script cambió, se vuelve a lanzar la versión nueva (PowerShell ya leyó la vieja)
  if ((Get-FileHash $PSCommandPath).Hash -ne $antes -and -not $env:IPCEER_RELANZADO) {
    Log "El script cambió: se relanza la versión nueva."
    $env:IPCEER_RELANZADO = "1"
    & powershell -NoProfile -ExecutionPolicy Bypass -File $PSCommandPath -Archivo $Archivo
    exit $LASTEXITCODE
  }
}
$bundle = Get-ChildItem -Path $Repo -Filter "ipceer-*.bundle" -ErrorAction SilentlyContinue | Sort-Object LastWriteTime | Select-Object -Last 1
if ($bundle -and (Get-Command git -ErrorAction SilentlyContinue)) {
  Paso "Código nuevo ($($bundle.Name))" { git pull --ff-only $bundle.FullName main 2>&1 | AlLog; if ($LASTEXITCODE -eq 0) { Remove-Item $bundle.FullName } }
} elseif ($bundle) {
  Log "Hay un paquete de código ($($bundle.Name)) pero git no está instalado: pedile a Claude que lo aplique."
}
Log "Versión del código: $(Get-Content "$Repo\.git\refs\heads\main" -ErrorAction SilentlyContinue)"

# 2. dependencias
Paso "Entorno de Python y dependencias" {
  if (-not (Test-Path $Python)) {
    if (Get-Command py -ErrorAction SilentlyContinue) { py -3 -m venv "$Repo\.venv" 2>&1 | AlLog } else { python -m venv "$Repo\.venv" 2>&1 | AlLog }
  }
  # sin internet pip se queda colgado reintentando: con red caída se saltea (el entorno ya instalado sirve)
  $enLinea = $true; try { [void][System.Net.Dns]::GetHostAddresses("pypi.org") } catch { $enLinea = $false }
  if ($enLinea) {
    & $Python -m pip install --upgrade pip --timeout 20 --retries 1 --disable-pip-version-check 2>&1 | AlLog
    & $Python -m pip install -e ".[ponderadores]" --timeout 20 --retries 1 --disable-pip-version-check 2>&1 | AlLog
  } else { Log "Sin internet (no se resuelve pypi.org): se saltea la actualización de dependencias." }
}
if (-not (Test-Path "$Repo\config\ponderadores_clase.csv")) {
  Paso "Ponderadores del INDEC" { & $Python scripts\extraer_ponderadores.py 2>&1 | AlLog }
}

# ¿está corriendo la base histórica 2016-2018?
$historico = $false
try { $historico = ((Get-ScheduledTask -TaskName "IPCEER historico" -ErrorAction Stop).State -eq "Running") } catch {}
if ($historico) { Log "La tarea 'IPCEER historico' está corriendo: no se reconsolida todo (lo hace ella al terminar)." }

# 3 a 9
Paso "Series del INDEC (IPC y CBA)" { Ipceer indec --forzar }
Paso "Combustibles (Energía y Georef)" { Ipceer combustibles }
Paso "SEPA: descarga" { Ipceer descargar }
Paso "SEPA: procesamiento" { Ipceer procesar }
# D-78: lo de SEPA sube a GitHub apenas se baja, antes de lo largo (tiendas en línea, cálculo): si la
# corrida se corta después, el día ya quedó en la PC y en GitHub
Paso "SEPA a GitHub" { & powershell -NoProfile -ExecutionPolicy Bypass -File "$Repo\scripts\subir_sepa.ps1" 2>&1 | AlLog }
Paso "Nombres de las cadenas" { Ipceer cadenas }
Paso "Municipios (Morón)" { Ipceer municipios }
Paso "Otras fuentes (traídas de GitHub)" { Ipceer otras --desde-github }
# D-76: el nodo con IPCEER_SCRAPEO=1 (la ThinkPad) releva las tiendas en línea él mismo; los demás solo
# rearman con lo que bajó GitHub. Lo propio y lo de GitHub conviven (gana lo de la PC) y se comparan.
$webEnPc = Select-String -Path "$Repo\config\config.yaml" -Pattern '^\s*relevar_en_pc:\s*true' -Quiet
if ($env:IPCEER_SCRAPEO -eq "1" -and $webEnPc) { Paso "Precios web (relevamiento propio)" { Ipceer web } }
else { Paso "Precios web (tiendas en línea)" { Ipceer web --sin-bajar } }
# Reconsolidar todo (2016 en adelante) tarda más de media hora: solo se hace si cambiaron las reglas
# de clasificación; si no, se consolidan solo las semanas y meses nuevos.
$reglas = (Get-FileHash "$Repo\config\clasificador.yaml").Hash + (Get-FileHash "$Repo\config\clasificacion_manual.csv" -ErrorAction SilentlyContinue).Hash
$marcaReglas = "$Repo\resultados\reglas_clasificacion.hash"
$reglasPrevias = if (Test-Path $marcaReglas) { Get-Content $marcaReglas -Raw } else { "" }
if ($historico -or ($reglasPrevias.Trim() -eq $reglas)) {
  Paso "Consolidación de semanas y meses" { Ipceer consolidar }
} else {
  Paso "Consolidación de semanas y meses (todo: cambiaron las reglas)" { Ipceer consolidar --todos; if ($LASTEXITCODE -eq 0 -or $LASTEXITCODE -eq $null) { $reglas | Out-File -Encoding ascii $marcaReglas } }
}
Paso "Variantes de método" { Ipceer variantes }
# la carrera de métodos es larga (en la ThinkPad llegó a 11 horas y frenó todo lo demás): una vez por
# semana, el domingo, o si se fuerza con IPCEER_CARRERA=1
if ((Get-Date).DayOfWeek -eq "Sunday" -or $env:IPCEER_CARRERA -eq "1") { Paso "Carrera de métodos" { Ipceer carrera } }
else { Log "Carrera de métodos: se corre los domingos." }
Paso "Cálculo" { IpceerConTope 60 calcular }
Paso "Tablero" { Ipceer sitio }
Paso "Resumen" { Ipceer estado }

# 10. base histórica 2016-2018: si no está corriendo, se relanza (sigue donde quedó)
if (-not $historico -and (Get-ScheduledTask -TaskName "IPCEER historico" -ErrorAction SilentlyContinue).State -ne "Disabled") {
  try {
    schtasks /Run /TN "IPCEER historico" 2>&1 | AlLog
    Log "Base histórica 2016-2018: relanzada (tarda varias horas; dejá la PC prendida y sin suspender)."
  } catch { Log "No se pudo relanzar la base histórica: $_" }
}

# 11. estado para el control: archivo local, aviso en Windows y copia en GitHub (si gh está conectado)
# los pasos van por archivo (pasados por parámetro se rompían las comillas y el control no veía los errores)
$Pasos | ConvertTo-Json | Out-File -Encoding utf8 "$Repo\resultados\ultima_corrida_pasos.json"
Paso "Estado de la base" { & powershell -NoProfile -ExecutionPolicy Bypass -File "$Repo\scripts\control.ps1" -Subir 2>&1 | AlLog }
# D-78: el backup de repos va al final, con tope de 20 minutos, y solo en la HP15 (o con IPCEER_BACKUP=1):
# en la ThinkPad se colgaba y la corrida nunca llegaba a subir nada
if (-not $env:IPCEER_NODO -or $env:IPCEER_NODO -eq "hp15" -or $env:IPCEER_BACKUP -eq "1") {
  Paso "Backup de repos (OneDrive)" {
    $j = Start-Job -ScriptBlock { param($r) & powershell -NoProfile -ExecutionPolicy Bypass -File "$r\scripts\backup_repos.ps1" 2>&1 } -ArgumentList $Repo
    if (Wait-Job $j -Timeout 1200) { Receive-Job $j | AlLog; $global:LASTEXITCODE = 0 } else { Stop-Job $j; "Backup de repos: más de 20 minutos, se corta" | AlLog; $global:LASTEXITCODE = 1 }
    Remove-Job $j -Force
  }
}
$fallidos = @($Pasos.GetEnumerator() | Where-Object { $_.Value -like "con errores*" } | ForEach-Object { $_.Key })
Cerrar $(if ($fallidos.Count) { "con errores" } else { "ok" }) $fallidos
Remove-Item "$Repo\logs\corrida_en_curso.csv" -ErrorAction SilentlyContinue

Log "Fin. Resumen de pasos:"
$Pasos.GetEnumerator() | ForEach-Object { Log ("   {0,-45} {1}" -f $_.Key, $_.Value) }
if (Test-Path "$Repo\resultados\estado.json") {
  Write-Host ""
  Write-Host "Estado de los datos (resultados\estado.json):"
  Get-Content "$Repo\resultados\estado.json" -Encoding UTF8 | Write-Host
}
Write-Host ""
Write-Host "Listo. Log completo: $Log"
Write-Host "El tablero quedó en $Repo\sitio\index.html y se publica solo en https://ipceer.tadeobessega.workers.dev"
