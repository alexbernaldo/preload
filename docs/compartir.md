# Compartir la app con un invitado (1–2 días, desde tu PC)

Con `HOSTED=1` la aplicación se puede enseñar a alguien de fuera a través de un túnel gratuito de Cloudflare (*quick tunnel*). El invitado entra con un código, ve los proyectos de ejemplo en solo lectura, puede crear y borrar los suyos y no puede tocar los ajustes. Sin `HOSTED` la aplicación funciona exactamente igual que siempre.

> Nada de esto abre un túnel por sí solo: el túnel lo abres tú con `scripts\compartir.ps1`.

## 1. Instalar cloudflared (una vez)

```powershell
winget install --id Cloudflare.cloudflared
```

Abre una terminal nueva y comprueba que responde con `cloudflared --version`. No hace falta cuenta de Cloudflare.

## 2. Generar el código de acceso (una vez)

El código no se guarda en ningún sitio: en `.env` solo va su hash (PBKDF2 con sal).

```powershell
.venv\Scripts\python.exe scripts\generar_codigo_acceso.py --aleatorio --escribir
```

- `--aleatorio` inventa un código de tres palabras y un número y lo muestra **una sola vez**: anótalo y pásaselo al invitado por un canal distinto al del enlace.
- Sin `--aleatorio` te pide un código tuyo (mínimo 8 caracteres) sin mostrarlo al escribir.
- Sin `--escribir` solo imprime la línea `ACCESS_CODE_HASH=…` para que la pegues tú en `.env`.
- Cambiar el código cierra todas las sesiones abiertas.

Ajustes opcionales en `.env` (valores por defecto entre paréntesis):

| Variable | Qué hace |
|---|---|
| `SESSION_HOURS` (48) | Caducidad de la sesión del invitado |
| `SHARED_BUDGET_EUR` (1.0) | Tope **total** de gasto con tu clave en el modo compartido (además de `MAX_BUDGET_EUR`, que sigue siendo por estudio) |
| `SHARED_EXAMPLES` (`Auditoría GEO · International House Madrid`) | Nombres de proyectos (separados por `|`) que el invitado ve en solo lectura. El ejemplo del kit lo es siempre |

## 3. Arrancar y parar

```powershell
.\scripts\compartir.ps1          # arranca la app (HOSTED=1, puerto 8000) y el túnel, y muestra el enlace
.\scripts\parar_compartir.ps1    # cierra túnel y app
```

`compartir.ps1` comprueba que cloudflared está instalado, que hay código de acceso y interfaz compilada (`frontend\dist`), arranca la app **solo en 127.0.0.1** (lo único que llega de fuera es el túnel), espera a `/api/health`, abre el túnel y escribe en grande el enlace `https://….trycloudflare.com`. El enlace cambia cada vez que abres el túnel.

Registros en `data\compartido\logs\` (`compartir.log`, `app.*.log`, `tunel.*.log`). La app arranca con `--log-level warning` y no escribe briefs, respuestas ni claves en ellos. El enlace actual queda también en `data\compartido\enlace.txt`.

Mientras esté compartido, tu PC tiene que estar encendido y sin suspender.

Ver «Que Windows no se suspenda» más abajo.

## 3 bis. Que Windows no se suspenda

Mientras esté compartido, el PC tiene que estar encendido, despierto y con red: si se suspende o hiberna, el túnel cae y el invitado deja de ver la app.

Por la interfaz: Configuración → Sistema → Inicio/apagado y batería → «Pantalla y suspensión» → «Nunca» en la suspensión (con corriente y, si es portátil, también con batería). Mejor con el cargador conectado.

Por terminal (PowerShell), con el mismo efecto y fácil de deshacer:

```powershell
# antes de compartir: no suspender ni hibernar con corriente (la pantalla puede apagarse)
powercfg /change standby-timeout-ac 0
powercfg /change hibernate-timeout-ac 0
# portátil: tapa cerrada = no hacer nada (si no, se suspende al cerrarla)
powercfg /setacvalueindex SCHEME_CURRENT SUB_BUTTONS LIDACTION 0
powercfg /setactive SCHEME_CURRENT
```

Al terminar, devuelve lo que tuvieras (por ejemplo 30 minutos de suspensión):

```powershell
powercfg /change standby-timeout-ac 30
powercfg /change hibernate-timeout-ac 180
powercfg /setacvalueindex SCHEME_CURRENT SUB_BUTTONS LIDACTION 1
powercfg /setactive SCHEME_CURRENT
```

Otros avisos: no apagues ni cierres sesión (cerrar sesión mata los procesos); pausa las actualizaciones de Windows durante la demo (Windows Update puede reiniciar el equipo); y si el repositorio está en OneDrive, pausa la sincronización para que no bloquee `data\compartido\` mientras la app escribe en él.

## 4. Qué ve y qué puede hacer el invitado

- Pantalla de acceso con el código y el aviso: «No subáis datos personales. Lo que creéis se guarda en este equipo y podéis borrarlo cuando queráis.»
- Sesión con cookie firmada (`HttpOnly`, `SameSite=Lax`, `Secure` a través del túnel) que caduca a las 48 h. Tras 5 intentos fallidos desde el mismo origen (o 25 en total) se bloquea el acceso 15 minutos.
- Toda la API exige la sesión salvo `/api/health`; `/api/docs` y `/api/openapi.json` no existen.
- **Ajustes**: solo lectura (modelos, búsqueda, topes); no puede cambiar la clave, probar la conexión ni desactivar el modo presentación, que va forzado. Sin «Calidad y trazas».
- **Ejemplos** (el del kit y los de `SHARED_EXAMPLES`): se ven completos, sin «Regenerar», «Añadir al estudio», «Aprobar» ni edición; el servidor también los rechaza (403).
- **Proyectos propios**: puede crearlos, editarlos y borrarlos. Cada invitado ve solo los suyos y los ejemplos; tus demás proyectos no aparecen.
- **Su propia clave de OpenRouter**: en Ajustes → «Usar mi propia clave». Solo vale para su sesión, vive en la memoria del servidor (nunca en `.env`, disco ni registros) y se borra al salir, al caducar la sesión o al reiniciar la app. Con ella, sus estudios se cobran en su cuenta y no cuentan para tu límite.
- **Gasto con tu clave**: se apunta en `data\compartido\gasto.json` (persiste entre reinicios) y se compara con `SHARED_BUDGET_EUR`. Antes de lanzar un estudio se comprueba que la estimación cabe en lo que queda, y al llegar al límite las llamadas con tu clave se bloquean con un aviso claro (barra superior y mensaje al lanzar). Para reiniciar el contador, borra ese fichero o súbelo en `.env`.

## 5. Moverlo a otro ordenador

1. Clona el repositorio (`git clone <url-del-repositorio>`) y cambia a la rama que uses (`git checkout demo-real`); instala dependencias (`python -m venv .venv`, `.venv\Scripts\pip install -r requirements.txt`) y compila la interfaz (`cd frontend; npm install; npm run build`).
2. Copia `.env` (contiene tu clave de OpenRouter y el hash del código; no lo subas al repositorio ni lo mandes por canales abiertos). Si prefieres otro código, genera uno nuevo en el equipo nuevo.
3. Copia `data\projects\` para llevar los proyectos (el de International House incluido) y, si quieres conservar las respuestas ya pagadas, la caché de llamadas `cache\` (en la raíz del repositorio). `data\compartido\` **no** hace falta: allí están el secreto de las cookies y el gasto acumulado, que empiezan de cero en el equipo nuevo.
4. Instala cloudflared (`winget`) y ejecuta `.\scripts\compartir.ps1`.

## 6. Limitaciones y seguridad

- Un *quick tunnel* no tiene garantías de disponibilidad: si el enlace deja de funcionar, ciérralo y ábrelo de nuevo con los scripts.
- Quien tenga el enlace **y** el código entra. Comparte el código aparte y cámbialo al terminar (o borra `ACCESS_CODE_HASH`: sin código nadie entra).
- Todo lo que cree el invitado se guarda en tu PC (`data\projects\`). Al terminar, bórralo desde la lista de proyectos o con la carpeta.
- No se ha previsto compartir más de una o dos personas a la vez: solo se ejecuta un análisis a la vez.
