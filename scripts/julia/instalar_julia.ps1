# Instala Julia (juliaup) y la extension de Julia para VS Code, prepara el proyecto y corre los modelos.
# Clic derecho > Ejecutar con PowerShell. Deja todo en instalar_julia.log, en esta misma carpeta.
$ErrorActionPreference = "Continue"
$aqui = $PSScriptRoot
Start-Transcript -Path (Join-Path $aqui "instalar_julia.log") -Force | Out-Null

function Buscar-Julia {
    $c = Get-Command julia -ErrorAction SilentlyContinue
    if ($c) { return $c.Source }
    foreach ($p in @("$env:LOCALAPPDATA\Microsoft\WindowsApps\julia.exe", "$env:LOCALAPPDATA\Programs\Julia\bin\julia.exe", "$env:USERPROFILE\.juliaup\bin\julia.exe")) {
        if (Test-Path $p) { return $p }
    }
    return $null
}

$julia = Buscar-Julia
if (-not $julia) {
    Write-Host "Instalando Julia con winget (Microsoft Store)..."
    winget install --id 9NJNWW8PVKMN -e --source msstore --accept-package-agreements --accept-source-agreements
    $julia = Buscar-Julia
}
if (-not $julia) {
    Write-Host "Probando con el paquete de winget..."
    winget install --id Julialang.Juliaup -e --source winget --accept-package-agreements --accept-source-agreements
    $env:Path = [System.Environment]::GetEnvironmentVariable("Path", "User") + ";" + [System.Environment]::GetEnvironmentVariable("Path", "Machine")
    $julia = Buscar-Julia
}
if (-not $julia) { Write-Host "ERROR: no se pudo instalar Julia."; Stop-Transcript | Out-Null; Read-Host "Enter para cerrar"; exit 1 }
Write-Host "Julia: $julia"
& $julia --version

$code = Get-Command code -ErrorAction SilentlyContinue
if (-not $code -and (Test-Path "$env:LOCALAPPDATA\Programs\Microsoft VS Code\bin\code.cmd")) { $code = "$env:LOCALAPPDATA\Programs\Microsoft VS Code\bin\code.cmd" }
if ($code) { & $code --install-extension julialang.language-julia --force } else { Write-Host "No encontre VS Code: instala la extension Julia desde VS Code." }

Write-Host "Preparando el proyecto (bajar paquetes, unos minutos)..."
$salida = Join-Path $aqui "julia_salida.txt"
Push-Location $aqui
& $julia --project="$aqui" preparar.jl *> $salida
Get-Content $salida -Tail 5
Write-Host "Corriendo los modelos..."
& $julia --project="$aqui" modelos_rubros.jl *>> $salida
Get-Content $salida -Tail 40
Pop-Location
Write-Host "FIN"
Stop-Transcript | Out-Null
