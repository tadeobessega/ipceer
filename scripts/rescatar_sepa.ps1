# Rescate de SEPA desde cualquier computadora en Argentina (sin instalar el IPCEER).
# Baja del portal los zips diarios que todavía no están en el release "sepa-archivo" y los sube.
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
  Write-Host "Probá desde otra conexión (otro wifi o datos del celular)."; return
}
$recursos = foreach ($r in $pkg.result.resources) {
  $texto = "$($r.description) $($r.name) $($r.url)"
  if ($r.url -like "*.zip" -and $texto -match '(\d{4}-\d{2}-\d{2})') { [pscustomobject]@{ Fecha = $Matches[1]; Url = $r.url } }
}
$faltan = @($recursos | Sort-Object Fecha -Unique | Where-Object { $hechos -notcontains "sepa_$($_.Fecha).zip" })
if (-not $faltan) { Write-Host "No falta ningún día. Listo." -ForegroundColor Green; return }
Write-Host "Faltan: $(($faltan | ForEach-Object Fecha) -join ', ')"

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
if (-not $bajados) { Write-Host "No se pudo bajar ningún día." -ForegroundColor Red; return }

# 4. Subir al release
$gh = Get-Command gh -ErrorAction SilentlyContinue
if ($gh) { & gh auth status 2>$null | Out-Null; $sesion = ($LASTEXITCODE -eq 0) } else { $sesion = $false }
if ($sesion) {
  foreach ($z in $bajados) { Write-Host "Subiendo $(Split-Path $z -Leaf)..."; & gh release upload $Tag $z --repo $Repo --clobber }
  Write-Host "Listo: los días quedaron en el release. El tablero los toma en la próxima corrida." -ForegroundColor Green
} else {
  Write-Host "Los zips quedaron en $Dir" -ForegroundColor Yellow
  Write-Host "Falta subirlos: instalá la CLI de GitHub (winget install GitHub.cli), iniciá sesión con 'gh auth login' y volvé a correr este comando,"
  Write-Host "o arrastralos a mano en https://github.com/$Repo/releases/edit/$Tag"
  Start-Process explorer.exe $Dir
}
