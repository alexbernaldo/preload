# Cierra el túnel de Cloudflare y la app que compartir.ps1 dejó abiertos.

$ErrorActionPreference = 'Continue'
$Raiz = Split-Path -Parent $PSScriptRoot
$Carpeta = Join-Path $Raiz 'data\compartido'
$Estado = Join-Path $Carpeta 'procesos.json'
$Registro = Join-Path $Carpeta 'logs\compartir.log'

function Anotar([string]$mensaje) {
    $linea = '{0}  {1}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $mensaje
    if (Test-Path (Split-Path $Registro)) { Add-Content -Path $Registro -Value $linea -Encoding UTF8 }
    Write-Host $linea
}

function Cerrar([int]$id, [string]$nombre) {
    if ($id -and (Get-Process -Id $id -ErrorAction SilentlyContinue)) {
        & taskkill.exe /PID $id /T /F | Out-Null  # el proceso y los que haya arrancado
        Anotar "$nombre cerrado (PID $id)."
    }
}

if (Test-Path $Estado) {
    $p = Get-Content $Estado -Raw | ConvertFrom-Json
    Cerrar ([int]$p.tunel) 'Túnel'
    Cerrar ([int]$p.app) 'App'
    Remove-Item $Estado -ErrorAction SilentlyContinue
}

# por si quedó algo suelto: túneles de esta máquina y la app de este proyecto en el puerto 8000
Get-Process -Name cloudflared -ErrorAction SilentlyContinue | ForEach-Object { Cerrar $_.Id 'cloudflared' }
Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -match 'uvicorn' -and $_.CommandLine -match 'backend\.main:app' } |
    ForEach-Object { Cerrar ([int]$_.ProcessId) 'App (uvicorn)' }

Remove-Item (Join-Path $Carpeta 'enlace.txt') -ErrorAction SilentlyContinue
$ocupado = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
if ($ocupado) { Write-Host ('Aviso: el puerto 8000 sigue ocupado por otro proceso (PID {0}).' -f $ocupado[0].OwningProcess) } else { Anotar 'Todo cerrado: ya no se comparte nada.' }
