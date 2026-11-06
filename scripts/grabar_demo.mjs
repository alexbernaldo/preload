// Graba el vídeo de la demo CAPTURANDO LA PANTALLA REAL: Chrome visible a pantalla completa (1920×1080, escala 100 %), cursor real
// del sistema con trayectorias humanas, scroll suave con easing y escritura con retardos variables. ffmpeg (ddagrab) graba a 60 fps.
//
//   node scripts/grabar_demo.mjs [carpeta_de_salida]        (ENSAYO=1: igual pero sin capturar vídeo)
//
// Requisitos: app en http://127.0.0.1:8000 con proveedor real y modo presentación; ffmpeg (imageio-ffmpeg); escritorio de Windows
// libre mientras dura la grabación (el ratón lo mueve el script). No lanza ningún estudio: el paso 3 sale de la caché y el borrador
// se archiva sin entrar en el paso 4. Los tiempos siguen al contenido; al terminar deja eventos.json (subtítulos y zooms) y
// scripts/postproducir_demo.py hace el montaje final.
import { createRequire } from 'node:module'
import { execFileSync, spawn } from 'node:child_process'
import { mkdirSync, writeFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { createInterface } from 'node:readline'
import { fileURLToPath } from 'node:url'

const REPO = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const require = createRequire(join(REPO, 'frontend', 'package.json'))
const { chromium } = require('@playwright/test')

const BASE = process.env.BASE_URL ?? 'http://127.0.0.1:8000'
const ENSAYO = Boolean(process.env.ENSAYO)
const SALIDA = resolve(process.argv[2] ?? 'demo_preload')
const PROYECTO = 'Auditoría GEO · International House Madrid'
mkdirSync(SALIDA, { recursive: true })
const FFMPEG = execFileSync('python', ['-c', 'import imageio_ffmpeg;print(imageio_ffmpeg.get_ffmpeg_exe())']).toString().trim()

// ---------------------------------------------------------------- cursor real (proceso auxiliar de Python)
const raton = spawn('python', [join(REPO, 'scripts', 'raton_os.py')], { stdio: ['pipe', 'pipe', 'inherit'] })
const respuestas = createInterface({ input: raton.stdout })
const cola = []
respuestas.on('line', (l) => cola.shift()?.(l))
const orden = (linea) => new Promise((ok) => { cola.push(ok); raton.stdin.write(linea + '\n') })
const posicion = async () => { const [, x, y] = (await orden('pos')).split(' '); return { x: Number(x), y: Number(y) } }

// ---------------------------------------------------------------- navegador visible a pantalla completa
const browser = await chromium.launch({ headless: false, ignoreDefaultArgs: ['--enable-automation'],
  args: ['--force-device-scale-factor=1', '--window-position=0,0', '--disable-infobars', '--no-first-run', '--hide-scrollbars'] })
const context = await browser.newContext({ viewport: null, locale: 'es-ES' })
const page = await context.newPage()
const cdp = await context.newCDPSession(page)
const { windowId } = await cdp.send('Browser.getWindowForTarget')
await cdp.send('Browser.setWindowBounds', { windowId, bounds: { windowState: 'fullscreen' } })
await page.goto(BASE + '/')
await page.waitForLoadState('networkidle')
const dims = await page.evaluate(() => ({ w: innerWidth, h: innerHeight, dpr: devicePixelRatio }))
if (dims.w !== 1920 || dims.h !== 1080 || dims.dpr !== 1) throw new Error(`La ventana no es de 1920×1080 a escala 100 %: ${JSON.stringify(dims)}`)

// ---------------------------------------------------------------- utilidades de tiempo y azar
const azar = (a, b) => a + Math.random() * (b - a)
const dormir = (s) => new Promise((r) => setTimeout(r, s * 1000))
let T0 = Date.now()
const tiempo = () => (Date.now() - T0) / 1000
const cues = []
const zooms = []
// Intervalos en que Chrome enseña la vista previa del enlace (esquina inferior izquierda): el montaje los difumina
const burbujas = []
let burbujaDesde = null
const cerrarBurbuja = (extra = 0.3) => { if (burbujaDesde !== null) { burbujas.push({ t0: Number(Math.max(0, burbujaDesde - 0.25).toFixed(2)), t1: Number((tiempo() + extra).toFixed(2)) }); burbujaDesde = null } }

// ---------------------------------------------------------------- movimiento humano
async function ir(x, y) {
  const o = await posicion()
  const d = Math.hypot(x - o.x, y - o.y)
  if (d < 3) return
  const dur = Math.min(1.35, Math.max(0.42, 0.38 + d / 1500)) * azar(0.92, 1.12) // más distancia, más velocidad punta y más duración
  cerrarBurbuja(0.15) // el cursor sale del enlace en el que estaba
  await orden(`move ${x.toFixed(1)} ${y.toFixed(1)} ${dur.toFixed(3)}`)
  if (await page.evaluate(({ x, y }) => !!document.elementFromPoint(x, y)?.closest('a[href]'), { x, y })) burbujaDesde = tiempo()
}
async function caja(loc) {
  const b = await loc.boundingBox()
  if (!b) throw new Error('Elemento sin caja: ' + loc)
  return b
}
// Scroll suave con easing (requestAnimationFrame) del elemento con scroll bajo el cursor, o de la página
async function desplazar(dy, dur = 2.2) {
  const p = await posicion()
  await page.evaluate(({ dy, dur, x, y }) => new Promise((fin) => {
    let el = document.elementFromPoint(x, y)
    const con = (e) => /(auto|scroll)/.test(getComputedStyle(e).overflowY) && e.scrollHeight > e.clientHeight + 2
    while (el && el !== document.body && !con(el)) el = el.parentElement
    const t = !el || el === document.body ? document.scrollingElement : el
    const y0 = t.scrollTop
    const t0 = performance.now()
    const suave = (u) => (u < 0.5 ? 4 * u * u * u : 1 - Math.pow(-2 * u + 2, 3) / 2)
    const paso = (ahora) => {
      const u = Math.min(1, (ahora - t0) / (dur * 1000))
      t.scrollTop = y0 + dy * suave(u)
      u < 1 ? requestAnimationFrame(paso) : fin()
    }
    requestAnimationFrame(paso)
  }), { dy, dur, x: p.x, y: p.y })
}
async function visible(loc, centro = 0.42) {
  const b = await caja(loc)
  if (b.y < 150 || b.y + b.height > 900) await desplazar(b.y + b.height / 2 - 1080 * centro, 1.1 + Math.abs(b.y - 540) / 900)
}
async function pausa(s) {
  if (s > 1) { // el cursor no se queda clavado: deslizamiento visible mientras se lee
    const p = await posicion()
    const saltos = s > 2.2 ? 2 : 1
    for (let i = 0; i < saltos; i++) {
      await orden(`move ${Math.min(1850, Math.max(80, p.x + azar(-34, 34))).toFixed(1)} ${Math.min(1000, Math.max(80, p.y + azar(-20, 20))).toFixed(1)} ${(s * 0.9 / saltos).toFixed(2)}`)
    }
    await dormir(s * 0.1)
  } else await dormir(s)
}
async function pulsar(loc) {
  await visible(loc)
  const b = await caja(loc)
  await ir(b.x + b.width * azar(0.35, 0.65), b.y + b.height * azar(0.4, 0.6))
  await dormir(azar(0.22, 0.42)) // hover breve antes del clic
  await orden('click')
  cerrarBurbuja(0.5) // al navegar desaparece la vista previa
}
async function pasar(loc, dx = 0.5, dy = 0.5) {
  await visible(loc)
  const b = await caja(loc)
  await ir(b.x + b.width * dx, b.y + b.height * dy)
}
async function escribir(texto) {
  for (const c of texto) {
    if (c === '\n') await page.keyboard.press('Enter')
    else await page.keyboard.type(c)
    await dormir(azar(0.03, 0.07))
  }
}
async function rellenar(loc, texto) {
  await pulsar(loc)
  await dormir(0.2)
  await escribir(texto)
}
// Espera a la red y a que desaparezca cualquier «Cargando…», esqueleto o indicador de ocupado
const esperarPantalla = async () => {
  await page.waitForLoadState('networkidle')
  await page.waitForFunction(() => !document.querySelector('.skeleton, [aria-busy="true"]')
    && ![...document.querySelectorAll('[role="status"]')].some((e) => /^Cargando/.test((e.textContent ?? '').trim())), null, { timeout: 20000 })
    .catch(() => console.warn('AVISO: la pantalla seguía cargando tras 20 s'))
  await dormir(0.45)
}
const verificaciones = []
// Cada cifra del subtítulo debe estar en la pantalla en el instante en que entra (admite el redondeo: «21 %» ↔ «21,3 %»)
const cue = (texto) => {
  cues.push({ t: Number(tiempo().toFixed(2)), texto })
  const nums = [...texto.matchAll(/(?<![\d,.])(\d+(?:,\d+)?)(?![\d,])/g)].map((m) => m[1]).filter((n) => Number(n.replace(',', '.')) >= 10 || n.includes(','))
  verificaciones.push(page.evaluate(() => document.body.innerText.replace(/\u00a0/g, ' ')).then((txt) => ({ texto: texto.slice(0, 50),
    faltan: nums.filter((n) => !new RegExp('(?<![\d,.])' + n.replace(',', '[,.]') + '(?:[,.]\d+)?(?!\d)').test(txt)) })))
}
// Esperas largas de una llamada a la IA: el montaje conserva el principio y recorta el resto
const esperas = []
async function esperando(promesa) {
  const a = tiempo()
  await promesa
  const b = tiempo()
  if (b - a > 3) esperas.push({ t0: Number(a.toFixed(2)), t1: Number(b.toFixed(2)) })
}
// Zoom suave 1,0→z sobre `loc` mientras dura la pausa (el montaje lo aplica en postproducción)
async function zoom(loc, { dur = 3.2, z = 1.3, dx = 0.5, dy = 0.5 } = {}) {
  await visible(loc, 0.34)
  const b = await caja(loc)
  const t = tiempo()
  zooms.push({ t0: Number((t + 0.15).toFixed(2)), t1: Number((t + dur).toFixed(2)), cx: Math.round(b.x + b.width * dx), cy: Math.round(b.y + b.height * dy), z })
  await pasar(loc, dx, dy)
  await pausa(Math.max(0.5, dur - 0.9))
}

// ---------------------------------------------------------------- comprobaciones previas
const lista = await (await page.request.get(`${BASE}/api/projects`)).json()
const antes = new Set(lista.map((p) => p.id))
if (!lista.find((p) => p.nombre === PROYECTO)) throw new Error(`Falta el proyecto «${PROYECTO}»`)
if (!(await (await page.request.get(`${BASE}/api/settings`)).json()).modo_presentacion) throw new Error('El modo presentación no está activado')
await orden('move 960 700 0.6')
const idProyecto = lista.find((p) => p.nombre === PROYECTO).id
const propuesta = await (await page.request.get(`${BASE}/api/projects/${idProyecto}/proposal`)).json()
const sello = propuesta.sello
if (!sello.aprobado) throw new Error('El sello de la propuesta no está aprobado')
if ((sello.incidencias ?? []).length) console.warn('AVISO: el sello tiene incidencias visibles:', JSON.stringify(sello.incidencias.map((i) => i.texto)))
const nCifras = sello.cifras_verificadas + sello.cifras_no_trazables
const nEjecuciones = propuesta.metadatos.ejecuciones

// ---------------------------------------------------------------- captura de pantalla (ffmpeg + gdigrab, 60 fps)
let ffmpeg = null
const RAW = join(SALIDA, 'captura_raw.mp4')
if (!ENSAYO) {
  // ddagrab (duplicación de escritorio por GPU) sostiene los 60 fps; gdigrab no pasa de ~35 en esta máquina
  ffmpeg = spawn(FFMPEG, ['-y', '-loglevel', 'error', '-f', 'lavfi', '-i', 'ddagrab=framerate=60:draw_mouse=1,hwdownload,format=bgra',
    '-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '14', '-pix_fmt', 'yuv420p', RAW], { stdio: ['pipe', 'inherit', 'inherit'] })
  await dormir(2.5)
}
// Destello magenta de 0,4 s: marca de sincronía para alinear el reloj del guion con el vídeo en el montaje
await page.evaluate(() => { const d = document.createElement('div'); d.id = '__destello'; d.style.cssText = 'position:fixed;inset:0;background:#ff00ff;z-index:2147483647'; document.body.appendChild(d) })
T0 = Date.now()
await dormir(0.4)
await page.evaluate(() => document.getElementById('__destello')?.remove())
await dormir(0.5)

// ================================================================== 1 · lista de proyectos
cue('Cada vez más gente pregunta a ChatGPT, Gemini, Claude o Perplexity qué elegir. Si tu marca no sale, no entra en la decisión.')
await pausa(1.2)
await pasar(page.getByRole('link', { name: PROYECTO }), 0.3)
await pausa(2)
await pasar(page.getByText('Prospecto').first())
await pausa(1.8)
await pasar(page.getByRole('link', { name: 'Ejemplo · Clínica Alborada Visión' }), 0.4)
await pausa(1.5)

// ================================================================== 2 · nuevo proyecto → prospecto → paso 3
await pulsar(page.getByRole('button', { name: 'Nuevo proyecto' }))
await esperarPantalla()
await pausa(0.8)
await pulsar(page.getByText('Prospecto (sin brief)'))
await pausa(0.4)
await pulsar(page.getByRole('button', { name: 'Continuar al paso 2' }))
await dormir(0.5)
await rellenar(page.getByPlaceholder('Ej. Urbanika Dental'), 'International House Madrid')
for (const texto of ['ihmadrid.com', 'academias de inglés', 'Madrid', 'British Council\nVaughan']) { // el tabulador pasa de un campo al siguiente
  await dormir(azar(0.18, 0.3))
  await page.keyboard.press('Tab')
  await dormir(0.15)
  await escribir(texto)
}
await pausa(0.6)
await pulsar(page.getByRole('button', { name: 'Continuar al paso 3' }))
const regionMarcas = page.getByRole('region', { name: 'Marcas del estudio' })
await regionMarcas.waitFor({ timeout: 4000 }).catch(async () => { // si no se han propuesto solas, se piden
  await pulsar(page.getByRole('button', { name: 'Proponer marcas' }))
  await esperando(regionMarcas.waitFor({ timeout: 60000 }))
})
cue('Con la marca, el sector y la ciudad, Preload propone competidores y preguntas reales. El consultor lo revisa y ve el coste antes de lanzar.')
await pausa(2.6)
await desplazar(250, 0.9)
await pulsar(page.getByRole('button', { name: 'Proponer banco' }))
await esperando(page.getByRole('region', { name: 'Banco de prompts' }).waitFor({ timeout: 60000 }))
await pausa(0.6)
await desplazar(380, 1.0)
await pausa(0.5)
await pulsar(page.getByRole('button', { name: /Rápido/ }))
await pulsar(page.getByRole('checkbox', { name: 'Activar ACA-LO-01' }))
await page.getByRole('status').filter({ hasText: /consultas? · coste estimado/ }).waitFor({ timeout: 15000 })
await zoom(page.getByRole('status').filter({ hasText: /coste estimado/ }), { dur: 2.8, dx: 0.3 })
for (const p of await (await page.request.get(`${BASE}/api/projects`)).json()) { // el borrador no se lanza: se archiva sin entrar en el paso 4
  if (!antes.has(p.id)) await page.request.patch(`${BASE}/api/projects/${p.id}`, { data: { archivado: true } })
}

// ================================================================== 3 · datos del estudio y una ejecución
await pulsar(page.getByRole('link', { name: 'Proyectos', exact: true }).first())
await esperarPantalla()
await pulsar(page.getByRole('link', { name: PROYECTO }))
await esperarPantalla()
await pausa(1.2)
const lateral = (nombre) => page.getByRole('link', { name: new RegExp(`^${nombre}`) }).first()
await pulsar(lateral('Datos del estudio'))
await esperarPantalla()
cue(`${nEjecuciones} respuestas reales de los cuatro asistentes, con el modelo exacto y las fuentes citadas.`)
await pausa(1.6)
await desplazar(320, 1.9)
await pausa(1.2)
await pulsar(page.getByRole('row').nth(5))
await page.getByText('Respuesta', { exact: true }).first().waitFor({ timeout: 15000 })
await pausa(2.4)
await desplazar(450, 2.6)
await pausa(2)
await page.keyboard.press('Escape')
await pausa(1)

// ================================================================== 4 · diagnóstico: espontánea y asistida
await pulsar(lateral('Diagnóstico'))
await esperarPantalla()
cue('Sin nombrarla, International House aparece en el 21 % de las respuestas: cuarta de seis. En ChatGPT y Claude, solo un 10 %.')
await pausa(1.4)
await zoom(page.getByText('Aparición espontánea', { exact: true }).first(), { dur: 3.4, dy: 1.6 })
await desplazar(520, 2.6)
await pausa(1.6)
await desplazar(420, 2.3)
await pausa(1.4)
await desplazar(-940, 1.8)
await pulsar(page.getByRole('button', { name: 'Asistida' }))
await esperarPantalla()
cue('Cuando se la nombra, la IA la valora muy bien: aparece en el 98 % y solo un 12,5 % son advertencias.')
await pausa(1.3)
await zoom(page.getByText('Aparición asistida', { exact: true }).first(), { dur: 3.4, dy: 1.6 })
await desplazar(480, 2.6)
await pausa(1.8)

// ================================================================== 5 · competencia
await pulsar(lateral('Competencia'))
await esperarPantalla()
cue('La IA recomienda 22 academias que no estaban en el radar.')
await pausa(1.8)
await desplazar(640, 3)
await pausa(1.2)
await zoom(page.getByRole('heading', { name: 'Marcas recomendadas que no estás monitorizando' }), { dur: 3.6, dx: 0.3, dy: 4 })
await desplazar(480, 2.6)
await pausa(1.4)

// ================================================================== 6 · hallazgos y plan
await pulsar(lateral('Hallazgos'))
await esperarPantalla()
await page.getByRole('button', { name: /Ver evidencias/ }).first().waitFor({ timeout: 20000 })
await desplazar(-4000, 0.5)
await dormir(0.3)
cue('Cada hallazgo lleva su cifra y sus evidencias. El consultor aprueba en cuatro puntos de control.')
const hallazgosVisibles = await page.getByRole('button', { name: /Ver evidencias/ }).evaluateAll((bs) => bs.filter((b) => { const r = b.getBoundingClientRect(); return r.top > 0 && r.bottom < innerHeight }).length)
if (hallazgosVisibles < 2) console.warn(`AVISO: solo ${hallazgosVisibles} hallazgo(s) con evidencias visibles al entrar`)
await pausa(3.2)
await desplazar(520, 2.6)
await pausa(1.6)
await pulsar(lateral('Plan'))
await esperarPantalla()
await page.getByRole('heading', { name: 'Cronograma por semanas' }).waitFor({ timeout: 20000 })
await page.getByRole('heading', { name: 'Acciones', exact: true }).waitFor({ timeout: 20000 })
await dormir(0.8)
await desplazar(-4000, 0.5)
await pausa(2.2)
await pasar(page.getByRole('heading', { name: 'Cronograma por semanas' }), 0.2, 1)
await pausa(2.2)

// ================================================================== 7 · propuesta
await pulsar(lateral('Propuesta'))
await esperarPantalla()
cue(`Propuesta lista para enviar. Un revisor comprueba que cada cifra existe en los datos: ${sello.cifras_verificadas} de ${nCifras}.`)
await pausa(1.2)
await zoom(page.getByText(/cifras trazables/).first(), { dur: 3.2, dx: 0.4 })
await desplazar(560, 3)
await pausa(1.5)
await desplazar(460, 2.8)
await pausa(1.2)
await pulsar(page.getByRole('tab', { name: 'Correo comercial' }))
await pausa(0.9)
await pasar(page.getByText(/^Les escribe/).first(), 0.3)   // el cursor acompaña la lectura del correo
await pausa(1)
await pasar(page.getByText(/Cuando se nombra a la academia/).first(), 0.5)
await pausa(1)
await pasar(page.getByRole('button', { name: 'Copiar correo' }), 0.5)
await pausa(0.8)

// ================================================================== 8 · resumen con el coste total
await pulsar(lateral('Resumen'))
await esperarPantalla()
cue('Estudio completo con cuatro asistentes: menos de 2 €. El código calcula, la IA interpreta, el consultor decide.')
await pausa(0.9)
await pasar(page.getByText('Aparición espontánea', { exact: true }).first(), 0.3, 1.5)
await pausa(0.9)
await pasar(page.getByText(/Cifras trazables/i).first(), 0.3, 1.5)
await pausa(0.9)
await pasar(page.getByText(/Coste total/).first(), 0.6)
await pausa(1.4)

const fin = Number((tiempo() + 0.5).toFixed(2))
await dormir(0.5)
if (ffmpeg) {
  ffmpeg.stdin.write('q\n')
  await new Promise((r) => ffmpeg.on('close', r))
}
raton.stdin.write('quit\n')
await browser.close()
cerrarBurbuja()
for (const v of await Promise.all(verificaciones)) console.log(v.faltan.length ? `FALTA EN PANTALLA ${JSON.stringify(v.faltan)} · ${v.texto}` : `cifras en pantalla ✓ · ${v.texto}`)
writeFileSync(join(SALIDA, 'eventos.json'), JSON.stringify({ flash_dur: 0.4, fin, cues, zooms, burbujas, esperas }, null, 1))
console.log(`listo en ${fin.toFixed(1)} s · ${cues.length} subtítulos · ${zooms.length} zooms · ${burbujas.length} vistas previas de enlace`, ENSAYO ? '(ensayo, sin vídeo)' : RAW)
