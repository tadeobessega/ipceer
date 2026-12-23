# Sube a GitHub lo de SEPA que todavía no está allá (D-78). Idempotente y rápido: se puede correr
# cuantas veces se quiera, también mientras corre la actualización diaria (solo lee archivos).
#   1. zips sepa_AAAA-MM-DD.zip de los últimos 14 días que falten en el release sepa-archivo;
#   2. paneles diarios que falten en la rama datos-base (subir_paneles.py);
#   3. latido mínimo estado_<nodo>.json si el de GitHub es más viejo (lo lee vigilancia.yml).
# Antes de eso, en la ThinkPad (o con IPCEER_HISTORICO=1), deja bajando en segundo plano el archivo público
# de SEPA desde agosto de 2024 (sepa_historico.ps1, D-89): no demora la subida ni depende de GitHub.
# Lo llaman actualizar_todo.ps1 (apenas termina SEPA, antes de lo largo) y guardia.ps1 (cada 2 h).
param([switch]$SinLatido)
$ErrorActionPreference = "Continue"
$Repo = Split-Path -Parent $PSScriptRoot
if (-not (Test-Path "$Repo\.git")) { $Repo = "$env:USERPROFILE\Documents\ipceer" }
$R = "tadeobessega/ipceer"
$Nodo = if ($env:IPCEER_NODO) { $env:IPCEER_NODO.ToLower() } else { "hp15" }
$ArchivoSepa = if ($env:IPCEER_ARCHIVO) { $env:IPCEER_ARCHIVO } else { "$env:USERPROFILE\Documents\SEPA" }
$Py = if (Test-Path "$Repo\.venv\Scripts\python.exe") { "$Repo\.venv\Scripts\python.exe" } else { "python" }
if (($Nodo -eq "thinkpad" -or $env:IPCEER_HISTORICO -eq "1") -and (Test-Path "$Repo\scripts\sepa_historico.ps1")) {
  & powershell -NoProfile -ExecutionPolicy Bypass -File "$Repo\scripts\sepa_historico.ps1" -EnSegundoPlano 2>&1 | Write-Output
}
if (-not (Get-Command gh -ErrorAction SilentlyContinue)) { Write-Output "subir_sepa: falta GitHub CLI"; exit 1 }
cmd /c "gh auth status >nul 2>&1"
if ($LASTEXITCODE -ne 0) { Write-Output "subir_sepa: GitHub CLI no está conectado"; exit 1 }

$err = 0
# 1. zips
$arriba = @(gh release view sepa-archivo -R $R --json assets -q ".assets[].name" 2>$null)
if ($LASTEXITCODE -ne 0 -or -not $arriba.Count) { Write-Output "subir_sepa: no se pudo leer el release"; $err++ }
else {
  Get-ChildItem "$ArchivoSepa\sepa_*.zip" -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -ge ("sepa_" + (Get-Date).AddDays(-14).ToString("yyyy-MM-dd")) -and $arriba -notcontains $_.Name } |
    Sort-Object Name | ForEach-Object {
      Write-Output "Subiendo $($_.Name) ($([math]::Round($_.Length/1MB)) MB)"
      $ok = $false
      for ($i = 1; $i -le 3 -and -not $ok; $i++) {
        gh release upload sepa-archivo $_.FullName -R $R 2>&1 | Write-Output
        if ($LASTEXITCODE -eq 0) { $ok = $true } else { Start-Sleep ($i * 30) }
      }
      if (-not $ok) { Write-Output "ERROR: no se pudo subir $($_.Name)"; $err++ }
    }
}
# 2. paneles diarios
& $Py "$Repo\scripts\subir_paneles.py" 2>&1 | Write-Output
if ($LASTEXITCODE -ne 0) { $err++ }

# 3. latido mínimo (control.ps1 después lo reemplaza por el completo)
if (-not $SinLatido) {
  $ult = (Get-ChildItem "$ArchivoSepa\sepa_*.zip" -ErrorAction SilentlyContinue | Sort-Object Name | Select-Object -Last 1).Name
  $ultDia = if ($ult) { $ult.Substring(5, 10) } else { "" }
  $lat = [ordered]@{ corrida = (Get-Date -Format s); ultimo_dia = $ultDia; nodo = $Nodo; fase = "sepa"; errores_subida = $err }
  $f = "$env:TEMP\estado_$Nodo.json"
  # no pisar un latido completo más nuevo que este
  $previo = "$env:TEMP\estado_$($Nodo)_previo.json"
  gh release download sepa-archivo -R $R -p "estado_$Nodo.json" -O $previo --clobber 2>$null
  $pisar = $true
  if (Test-Path $previo) { try { $p = Get-Content $previo -Raw | ConvertFrom-Json; if ($p.ultimo_dia -gt $ultDia -or ($p.ultimo_dia -eq $ultDia -and -not $p.fase -and ([datetime]$p.corrida) -gt (Get-Date).AddHours(-6))) { $pisar = $false } } catch {} }
  if ($pisar) {
    $lat | ConvertTo-Json | Out-File -Encoding utf8 $f
    gh release upload sepa-archivo $f --clobber -R $R 2>&1 | Out-Null
    Write-Output "Latido $Nodo subido (último día $ultDia)"
  }
}
if ($err) { Write-Output "subir_sepa: $err errores"; exit 1 }
Write-Output "subir_sepa: todo lo de SEPA de esta PC está en GitHub"
