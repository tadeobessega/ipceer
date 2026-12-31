# Rescate de SEPA y del surtidor de combustibles desde cualquier computadora en Argentina (sin instalar el IPCEER).
# 1) Baja del portal los zips diarios de SEPA que no están en el release "sepa-archivo" y los sube.
# 2) Guarda la foto del día de "Precios en surtidor" (Energía) en la rama datos-base, como hace la PC:
#    ese dataset solo muestra los precios vigentes, así que un día que nadie baja no se recupera.
# Uso (PowerShell):
#   irm https://raw.githubusercontent.com/tadeobessega/ipceer/main/scripts/rescatar_sepa.ps1 | iex
# Para subir hace falta la CLI de GitHub con sesión iniciada (winget install GitHub.cli; gh auth login).
# Sin ella, los zips quedan en la carpeta Descargas\sepa_rescate para subirlos a mano al release.

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"   # acelera Invoke-WebRequest
$Repo = "tadeobessega/ipceer"; $Tag = "sepa-archivo"
$Api = "https://datos.produccion.gob.ar/api/3/action/package_show?id=sepa-precios"
$UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"
$Dir = Join-Path ([Environment]::GetFolderPath("UserProfile")) "Downloads\sepa_rescate"
New-Item -ItemType Directory -Force -Path $Dir | Out-Null
Add-Type -AssemblyName System.IO.Compression.FileSystem

# 1. Qué ya está respaldado
$rel = Invoke-RestMethod "https://api.github.com/repos/$Repo/releases/tags/$Tag" -Headers @{ "User-Agent" = "ipceer-rescate" }
$hechos = @($rel.assets | ForEach-Object { $_.name })
Write-Host "En el release hay $(@($hechos | Where-Object { $_ -like 'sepa_*.zip' }).Count) zips de SEPA."

# 2. Qué ofrece el portal
try {
  $pkg = Invoke-RestMethod $Api -UserAgent $UA -TimeoutSec 120
} catch {
  Write-Host "El portal no respondió desde esta computadora: $($_.Exception.Message)" -ForegroundColor Red
  Write-Host "Probá desde otra conexión (otro wifi o datos del celular)."; $pkg = $null
}
$recursos = if ($pkg) { foreach ($r in $pkg.result.resources) {
  $texto = "$($r.description) $($r.name) $($r.url)"
  if ($r.url -like "*.zip" -and $texto -match '(\d{4}-\d{2}-\d{2})') { [pscustomobject]@{ Fecha = $Matches[1]; Url = $r.url } }
} }
$faltan = @($recursos | Sort-Object Fecha -Unique | Where-Object { $hechos -notcontains "sepa_$($_.Fecha).zip" })
if ($pkg -and -not $faltan) { Write-Host "SEPA: no falta ningún día." -ForegroundColor Green }
if ($faltan) { Write-Host "Faltan: $(($faltan | ForEach-Object Fecha) -join ', ')" }

# 3. Bajar y verificar
$bajados = @()
foreach ($f in $faltan) {
  $dest = Join-Path $Dir "sepa_$($f.Fecha).zip"
  for ($i = 1; $i -le 3; $i++) {
    try {
      Write-Host "Bajando $($f.Fecha) (intento $i)..."
      Invoke-WebRequest $f.Url -OutFile $dest -UserAgent $UA -TimeoutSec 1800
      [IO.Compression.ZipFile]::OpenRead($dest).Dispose()
      $bajados += $dest; Write-Host ("  ok, {0:N0} MB" -f ((Get-Item $dest).Length / 1MB)); break
    } catch {
      Write-Host "  falló: $($_.Exception.Message)" -ForegroundColor Yellow
      Remove-Item $dest -ErrorAction SilentlyContinue; Start-Sleep 10
    }
  }
}
if ($faltan -and -not $bajados) { Write-Host "No se pudo bajar ningún día de SEPA." -ForegroundColor Red }

# 4. Subir al release (en Windows PowerShell 5.1 un comando externo que escribe en stderr corta el script con "Stop")
$ErrorActionPreference = "Continue"
$gh = Get-Command gh -ErrorAction SilentlyContinue
if ($gh) { & gh auth status 2>$null | Out-Null; $sesion = ($LASTEXITCODE -eq 0) } else { $sesion = $false }
if ($bajados -and $sesion) {
  foreach ($z in $bajados) { Write-Host "Subiendo $(Split-Path $z -Leaf)..."; & gh release upload $Tag $z --repo $Repo --clobber }
  Write-Host "Listo: los días quedaron en el release. El tablero los toma en la próxima corrida." -ForegroundColor Green
} elseif ($bajados) {
  Write-Host "Los zips quedaron en $Dir" -ForegroundColor Yellow
  Write-Host "Falta subirlos: instalá la CLI de GitHub (winget install GitHub.cli), iniciá sesión con 'gh auth login' y volvé a correr este comando,"
  Write-Host "o arrastralos a mano en https://github.com/$Repo/releases/edit/$Tag"
  Start-Process explorer.exe $Dir
}

# 5. Precios en surtidor (Energía): la foto de hoy, a datos-base/combustibles/surtidor/AAAA-MM-DD.csv.gz
$hoy = (Get-Date).ToString("yyyy-MM-dd")
$ruta = "combustibles/surtidor/$hoy.csv.gz"
try {
  $ya = $true; Invoke-RestMethod "https://api.github.com/repos/$Repo/contents/$($ruta)?ref=datos-base" -Headers @{ "User-Agent" = "ipceer-rescate" } | Out-Null
} catch { $ya = $false }
if ($ya) { Write-Host "Surtidor: la foto de hoy ya está guardada." -ForegroundColor Green; return }
$url = $null
try {
  $res = Invoke-RestMethod "https://datos.energia.gob.ar/api/3/action/package_search?q=precios%20surtidor&rows=20" -UserAgent $UA -TimeoutSec 120
  foreach ($p in $res.result.results) { foreach ($r in $p.resources) {
    $n = "$($r.name) $($r.url)".ToLower()
    if (-not $url -and $n -like "*surtidor*" -and ($r.format -eq "CSV" -or $n -like "*.csv")) { $url = $r.url }
  } }
} catch { Write-Host "Surtidor: Energía no respondió: $($_.Exception.Message)" -ForegroundColor Red; return }
if (-not $url) { Write-Host "Surtidor: no encontré el archivo en el catálogo de Energía." -ForegroundColor Red; return }
$csv = Join-Path $Dir "surtidor_$hoy.csv"; $gz = Join-Path $Dir "$hoy.csv.gz"
Write-Host "Surtidor: bajando la foto de hoy..."
try { Invoke-WebRequest $url -OutFile $csv -UserAgent $UA -TimeoutSec 600 -ErrorAction Stop }
catch { Write-Host "Surtidor: no se pudo bajar: $($_.Exception.Message)" -ForegroundColor Red; return }
$in = [IO.File]::OpenRead($csv); $out = [IO.File]::Create($gz)
$z = New-Object IO.Compression.GZipStream($out, [IO.Compression.CompressionMode]::Compress)
$in.CopyTo($z); $z.Dispose(); $out.Dispose(); $in.Dispose()
Write-Host ("  ok, {0:N1} MB comprimido" -f ((Get-Item $gz).Length / 1MB))
if (-not $sesion) { Write-Host "Surtidor: sin sesión de GitHub, queda en $gz para subir después." -ForegroundColor Yellow; return }
$body = Join-Path $Dir "surtidor_body.json"
@{ message = "Precios en surtidor $hoy (rescate desde otra computadora)"; branch = "datos-base"
   content = [Convert]::ToBase64String([IO.File]::ReadAllBytes($gz)) } | ConvertTo-Json | Set-Content $body -Encoding ascii
& gh api -X PUT "repos/$Repo/contents/$ruta" --input $body | Out-Null
if ($LASTEXITCODE -eq 0) { Write-Host "Surtidor: guardado en datos-base." -ForegroundColor Green } else { Write-Host "Surtidor: no se pudo subir; queda en $gz" -ForegroundColor Red }
Remove-Item $body, $csv -ErrorAction SilentlyContinue
