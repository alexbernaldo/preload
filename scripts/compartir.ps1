# Comparte la app unos días desde este equipo con un túnel gratuito de Cloudflare (quick tunnel).
#
#   .\scripts\compartir.ps1            arranca la app en modo compartido (HOSTED=1) en el puerto 8000 y abre el túnel
#   .\scripts\parar_compartir.ps1      lo cierra todo
#
# Antes de la primera vez: instalar cloudflared y generar el código de acceso (ver docs\compartir.md).
# El script no escribe nunca el código ni la clave de OpenRouter en pantalla ni en los registros.

$ErrorActionPreference = 'Stop'
$Raiz = Split-Path -Parent $PSScriptRoot
Set-Location $Raiz
$Puerto = 8000
$Carpeta = Join-Path $Raiz 'data\compartido'
$Logs = Join-Path $Carpeta 'logs'
New-Item -ItemType Directory -Force -Path $Logs | Out-Null
$Registro = Join-Path $Logs 'compartir.log'
$Estado = Join-Path $Carpeta 'procesos.json'

function Anotar([string]$mensaje) {
    $linea = '{0}  {1}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $mensaje
    Add-Content -Path $Registro -Value $linea -Encoding UTF8
    Write-Host $linea
}

function Fallar([string]$mensaje) {
    Anotar "ERROR: $mensaje"
    exit 1
}

# 1. cloudflared instalado
$cloudflared = Get-Command cloudflared -ErrorAction SilentlyContinue
if (-not $cloudflared) {
    Fallar 'No encuentro cloudflared. Instálalo con:  winget install --id Cloudflare.cloudflared  (y abre una terminal nueva).'
}

# 2. entorno de Python, interfaz compilada y código de acceso configurado
$Python = Join-Path $Raiz '.venv\Scripts\python.exe'
if (-not (Test-Path $Python)) { Fallar 'No encuentro .venv\Scripts\python.exe. Crea el entorno virtual (ver README).' }
if (-not (Test-Path (Join-Path $Raiz 'frontend\dist\index.html'))) { Fallar 'Falta la interfaz compilada. Ejecuta:  cd frontend; npm install; npm run build' }
$EnvFile = Join-Path $Raiz '.env'
$hayCodigo = (Test-Path $EnvFile) -and (Select-String -Path $EnvFile -Pattern '^\s*ACCESS_CODE_HASH=\S+' -Quiet)
if (-not $hayCodigo) { Fallar 'Falta el código de acceso. Genéralo con:  .venv\Scripts\python.exe scripts\generar_codigo_acceso.py --escribir' }

# 3. el puerto debe estar libre (si hay otra instancia, se para primero)
if (Get-NetTCPConnection -LocalPort $Puerto -State Listen -ErrorAction SilentlyContinue) {
    Fallar "El puerto $Puerto está ocupado. Cierra la app que lo usa o ejecuta .\scripts\parar_compartir.ps1."
}

# 4. la app, en modo compartido y solo accesible desde este equipo (el túnel es lo único que llega de fuera)
$env:HOSTED = '1'
$app = Start-Process -FilePath $Python -ArgumentList @('-m', 'uvicorn', 'backend.main:app', '--host', '127.0.0.1', '--port', "$Puerto", '--log-level', 'warning') `
    -WorkingDirectory $Raiz -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $Logs 'app.out.log') -RedirectStandardError (Join-Path $Logs 'app.err.log')
Anotar "App arrancada en modo compartido (PID $($app.Id))."

$listo = $false
for ($i = 0; $i -lt 40; $i++) {
    Start-Sleep -Milliseconds 750
    try {
        if ((Invoke-RestMethod -Uri "http://127.0.0.1:$Puerto/api/health" -TimeoutSec 2).ok) { $listo = $true; break }
    } catch { }
}
if (-not $listo) {
    Stop-Process -Id $app.Id -Force -ErrorAction SilentlyContinue
    Fallar 'La app no ha respondido en /api/health. Mira data\compartido\logs\app.err.log.'
}

# 5. el túnel
$salidaTunel = Join-Path $Logs 'tunel.out.log'
$errTunel = Join-Path $Logs 'tunel.err.log'
Remove-Item $salidaTunel, $errTunel -ErrorAction SilentlyContinue
$tunel = Start-Process -FilePath $cloudflared.Source -ArgumentList @('tunnel', '--no-autoupdate', '--url', "http://localhost:$Puerto") `
    -WindowStyle Hidden -PassThru -RedirectStandardOutput $salidaTunel -RedirectStandardError $errTunel
Anotar "Túnel arrancándose (PID $($tunel.Id))."

@{ app = $app.Id; tunel = $tunel.Id; arrancado = (Get-Date -Format 'o') } | ConvertTo-Json | Set-Content -Path $Estado -Encoding UTF8

$enlace = $null
for ($i = 0; $i -lt 60 -and -not $enlace; $i++) {
    Start-Sleep -Milliseconds 750
    foreach ($f in @($errTunel, $salidaTunel)) {
        if (Test-Path $f) {
            $m = Select-String -Path $f -Pattern 'https://[a-z0-9-]+\.trycloudflare\.com' -ErrorAction SilentlyContinue | Select-Object -First 1
            if ($m) { $enlace = $m.Matches[0].Value; break }
        }
    }
    if ($tunel.HasExited) { break }
}
if (-not $enlace) {
    Anotar 'El túnel no ha dado ningún enlace. Mira data\compartir\logs\tunel.err.log; paro todo.'
    & (Join-Path $PSScriptRoot 'parar_compartir.ps1')
    exit 1
}

Set-Content -Path (Join-Path $Carpeta 'enlace.txt') -Value $enlace -Encoding UTF8
Anotar "Enlace publicado: $enlace"
Write-Host ''
Write-Host '  ==========================================================' -ForegroundColor Green
Write-Host ''
Write-Host "      $enlace" -ForegroundColor Green
Write-Host ''
Write-Host '  ==========================================================' -ForegroundColor Green
Write-Host ''
Write-Host '  Pásale ese enlace y el código de acceso (por otro canal).'
Write-Host '  El enlace cambia cada vez que se abre el túnel. Para cerrar:  .\scripts\parar_compartir.ps1'
Write-Host "  Registros en $Logs"
