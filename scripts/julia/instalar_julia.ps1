# Instala Julia (juliaup) y la extension de Julia para VS Code. Clic derecho > Ejecutar con PowerShell.
winget install --id 9NJNWW8PVKMN -e --source msstore --accept-package-agreements --accept-source-agreements
$code = Get-Command code -ErrorAction SilentlyContinue
if ($code) { code --install-extension julialang.language-julia } else { Write-Host "No encontre VS Code en el PATH: instala la extension Julia desde VS Code." }
$env:Path = [System.Environment]::GetEnvironmentVariable("Path","User") + ";" + [System.Environment]::GetEnvironmentVariable("Path","Machine")
julia --project="$PSScriptRoot" -e 'using Pkg; Pkg.instantiate(); println("Listo")'
Read-Host "Enter para cerrar"
