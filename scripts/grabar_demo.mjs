// Graba el vídeo de la demo con Playwright (recordVideo, cursor visible, movimientos y scroll suaves). Se graba en 1440×810
// (la interfaz se lee mejor) y scripts/subtitular_demo.py lo escala a 1920×1080 al convertirlo a MP4.
//
//   node scripts/grabar_demo.mjs [carpeta_de_salida]     (RAPIDO=1: ensayo sin vídeo y con pausas cortas)
//
// Requiere la app en http://127.0.0.1:8000 con el proveedor real y el modo presentación activado. No lanza ningún estudio:
// el paso 3 del asistente sale de la caché y el borrador se archiva sin entrar en el paso 4. Las pausas se miden contra el
// reloj del vídeo para que cada tramo empiece en el segundo de su subtítulo.
import { createRequire } from 'node:module'
import { mkdirSync, writeFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const REPO = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const require = createRequire(join(REPO, 'frontend', 'package.json'))
const { chromium } = require('@playwright/test')

const BASE = process.env.BASE_URL ?? 'http://127.0.0.1:8000'
const RAPIDO = Boolean(process.env.RAPIDO)
const SALIDA = resolve(process.argv[2] ?? 'demo_preload')
const PROYECTO = 'Auditoría GEO · International House Madrid'
mkdirSync(SALIDA, { recursive: true })

const browser = await chromium.launch({ args: ['--hide-scrollbars'] })
const context = await browser.newContext({
  viewport: { width: 1440, height: 810 }, // se escala a 1920×1080 en el vídeo: la interfaz se lee mejor
  deviceScaleFactor: 1,
  locale: 'es-ES',
  ...(RAPIDO ? {} : { recordVideo: { dir: SALIDA, size: { width: 1440, height: 810 } } }),
})
// Puntero visible que sigue al ratón (en vídeo no se ve el cursor del sistema)
await context.addInitScript(() => {
  const poner = () => {
    if (document.getElementById('__puntero')) return
    const p = document.createElement('div')
    p.id = '__puntero'
    p.innerHTML = '<svg width="28" height="28" viewBox="0 0 24 24"><path d="M3 2l7.5 19 2.6-7.4L20.5 11z" fill="#111" stroke="#fff" stroke-width="1.6" stroke-linejoin="round"/></svg>'
    p.style.cssText = 'position:fixed;left:0;top:0;width:28px;height:28px;pointer-events:none;z-index:2147483647;transform:translate(-4px,-2px);will-change:left,top;filter:drop-shadow(0 2px 3px rgba(0,0,0,.35))'
    try { const s = JSON.parse(sessionStorage.getItem('__ptr') ?? 'null'); if (s) { p.style.left = s.x + 'px'; p.style.top = s.y + 'px' } } catch {}
    document.documentElement.appendChild(p)
  }
  document.addEventListener('DOMContentLoaded', poner)
  window.addEventListener('mousemove', (e) => {
    poner()
    const p = document.getElementById('__puntero')
    if (p) { p.style.left = e.clientX + 'px'; p.style.top = e.clientY + 'px' }
    try { sessionStorage.setItem('__ptr', JSON.stringify({ x: e.clientX, y: e.clientY })) } catch {}
  }, true)
})
const page = await context.newPage()
const T0 = Date.now()
const K = RAPIDO ? 0.15 : 1
const ahora = () => (Date.now() - T0) / 1000
const marcas = []
const pausa = (s) => page.waitForTimeout(s * 1000 * K)
async function hasta(seg, nombre) {
  marcas.push({ nombre, previsto: seg, real: Number(ahora().toFixed(1)) })
  if (RAPIDO) return
  // mientras se espera al siguiente tramo el puntero deriva despacio (la pantalla no se queda congelada)
  let giro = 0
  while (seg - ahora() > 2.4) {
    giro += 1
    const dx = Math.sin(giro * 1.7) * 90
    const dy = Math.cos(giro * 2.3) * 45
    await mover(Math.min(1380, Math.max(60, ptr.x + dx)), Math.min(740, Math.max(60, ptr.y + dy)), 2.2)
  }
  const falta = seg - ahora()
  if (falta > 0) await page.waitForTimeout(falta * 1000)
  else console.warn(`⚠ ${nombre}: ${(-falta).toFixed(1)} s de retraso`)
}

let ptr = { x: 960, y: 540 }
const suave = (t) => (t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2)
async function mover(x, y, dur = 0.8) {
  dur *= 0.65 // el puntero va algo más ágil: así cada tramo cabe en su hueco
  const pasos = Math.max(8, Math.round(dur * 40 * (RAPIDO ? 0.3 : 1)))
  const a = { ...ptr }
  for (let i = 1; i <= pasos; i++) {
    const e = suave(i / pasos)
    await page.mouse.move(a.x + (x - a.x) * e, a.y + (y - a.y) * e)
    if (!RAPIDO) await page.waitForTimeout(dur * 1000 / pasos)
  }
  ptr = { x, y }
}
async function haciaEl(loc, dur = 0.8, dx = 0.5, dy = 0.5) {
  await loc.scrollIntoViewIfNeeded()
  const b = await loc.boundingBox()
  if (!b) return
  await mover(b.x + b.width * dx, b.y + b.height * dy, dur)
}
async function pulsar(loc, dur = 0.8) {
  await haciaEl(loc, dur)
  await pausa(0.25)
  await loc.click()
}
async function escribir(loc, texto, retardo = 45) {
  await haciaEl(loc, 0.6)
  await loc.click()
  await loc.pressSequentially(texto, { delay: RAPIDO ? 0 : retardo })
}
// Scroll suave de la ventana (o del contenedor con scroll) en `dur` segundos
async function desplazar(dy, dur = 2) {
  const pasos = Math.max(6, Math.round(dur * 30 * (RAPIDO ? 0.3 : 1)))
  for (let i = 1; i <= pasos; i++) {
    const delta = dy * (suave(i / pasos) - suave((i - 1) / pasos))
    await page.mouse.wheel(0, delta)
    if (!RAPIDO) await page.waitForTimeout(dur * 1000 / pasos)
  }
}
const lateral = (nombre) => page.getByRole('link', { name: new RegExp(`^${nombre}`) }).first()
async function esperarPantalla() {
  await page.waitForLoadState('networkidle')
  await page.waitForTimeout(700 * K)
}

// --- compruebo que la app está en modo presentación y que existen los dos proyectos (el resto, archivados) ---
const lista = await (await page.request.get(`${BASE}/api/projects`)).json()
const antes = new Set(lista.map((p) => p.id))
const ih = lista.find((p) => p.nombre === PROYECTO)
if (!ih) throw new Error(`Falta el proyecto «${PROYECTO}»`)
if (!(await (await page.request.get(`${BASE}/api/settings`)).json()).modo_presentacion) throw new Error('El modo presentación no está activado')

// ------------------------------------------------------------------ 1 · lista de proyectos (0:00–0:20)
await page.goto(BASE + '/')
await esperarPantalla()
await mover(960, 300, 1.2)
await pausa(2)
await haciaEl(page.getByRole('link', { name: PROYECTO }), 1.4, 0.3, 0.5)
await pausa(3)
await haciaEl(page.getByText('Prospecto').first(), 1.4)
await pausa(2.5)
await mover(1700, 160, 1.6)
await pausa(2)

// ------------------------------------------------------------------ 2 · nuevo proyecto → prospecto → paso 3 (0:20–0:55)
await hasta(20, 'wizard')
await pulsar(page.getByRole('button', { name: 'Nuevo proyecto' }), 1)
await esperarPantalla()
await pulsar(page.getByText('Prospecto (sin brief)'), 0.9)
await pulsar(page.getByRole('button', { name: 'Continuar al paso 2' }), 0.8)
await escribir(page.getByPlaceholder('Ej. Urbanika Dental'), 'International House Madrid', 35)
await escribir(page.getByPlaceholder('urbanikadental.example'), 'ihmadrid.com', 35)
await escribir(page.getByPlaceholder('Sector de la marca'), 'academias de inglés', 35)
await escribir(page.getByPlaceholder('Valencia'), 'Madrid', 35)
await escribir(page.getByPlaceholder('Un competidor por línea'), 'British Council\nVaughan', 35)
await pausa(0.6)
await pulsar(page.getByRole('button', { name: 'Continuar al paso 3' }), 0.9)
await pulsar(page.getByRole('button', { name: 'Proponer marcas' }), 0.8)
await page.getByRole('region', { name: 'Marcas del estudio' }).waitFor({ timeout: 60000 })
await pausa(1.2)
await desplazar(250, 1.2)
await pulsar(page.getByRole('button', { name: 'Proponer banco' }), 0.9)
await page.getByRole('region', { name: 'Banco de prompts' }).waitFor({ timeout: 60000 })
await pausa(0.8)
await desplazar(600, 1.8)
await pausa(0.6)
await pulsar(page.getByRole('button', { name: /Rápido/ }), 0.9)
await pulsar(page.getByRole('checkbox', { name: 'Activar ACA-LO-01' }), 0.9)
await page.getByRole('status').filter({ hasText: /consultas? · coste estimado/ }).waitFor({ timeout: 15000 })
await desplazar(500, 1.2)
await haciaEl(page.getByRole('status').filter({ hasText: /coste estimado/ }), 0.9, 0.2)
await pausa(2.2)

// el borrador no se lanza: se archiva por API (sin pasar por el paso 4) y se vuelve a la lista
for (const p of await (await page.request.get(`${BASE}/api/projects`)).json()) {
  if (!antes.has(p.id)) await page.request.patch(`${BASE}/api/projects/${p.id}`, { data: { archivado: true } })
}

// ------------------------------------------------------------------ 3 · datos del estudio y una ejecución (0:55–1:20)
await hasta(55, 'datos')
await pulsar(page.getByRole('link', { name: 'Proyectos', exact: true }).first(), 0.9)
await esperarPantalla()
await pulsar(page.getByRole('link', { name: PROYECTO }), 1)
await esperarPantalla()
await pulsar(lateral('Datos del estudio'), 0.9)
await esperarPantalla()
await pausa(1)
await desplazar(320, 1.6)
await pausa(0.6)
const fila = page.getByRole('row').nth(5)
await pulsar(fila, 1)
await page.getByText('Respuesta', { exact: true }).first().waitFor({ timeout: 15000 })
await pausa(2)
await mover(1500, 600, 0.8)
await desplazar(450, 2.2)
await pausa(1.6)
await page.keyboard.press('Escape')
await pausa(0.6)

// ------------------------------------------------------------------ 4 · diagnóstico: espontánea (1:20) y asistida (1:40)
await hasta(80, 'diagnostico')
await pulsar(lateral('Diagnóstico'), 0.9)
await esperarPantalla()
await pausa(2.5)
await desplazar(520, 3)
await pausa(2.5)
await desplazar(420, 3)
await pausa(2)
await hasta(100, 'asistida')
await page.evaluate(() => window.scrollTo({ top: 0, behavior: 'smooth' }))
await pausa(1)
await pulsar(page.getByRole('button', { name: 'Asistida' }), 1)
await esperarPantalla()
await pausa(2.5)
await desplazar(480, 3)
await pausa(2.5)

// ------------------------------------------------------------------ 5 · competencia (1:55–2:20)
await hasta(115, 'competencia')
await pulsar(lateral('Competencia'), 0.9)
await esperarPantalla()
await pausa(3)
await desplazar(720, 3.5)
await pausa(2.5)
await desplazar(560, 3.5)
await pausa(3)

// ------------------------------------------------------------------ 6 · hallazgos y plan (2:20–2:45)
await hasta(140, 'hallazgos')
await pulsar(lateral('Hallazgos'), 0.9)
await esperarPantalla()
await pausa(2.2)
await desplazar(520, 3.2)
await pausa(2)
await pulsar(lateral('Plan'), 0.9)
await esperarPantalla()
await pausa(2.2)
await desplazar(520, 3.2)
await pausa(1.5)

// ------------------------------------------------------------------ 7 · propuesta (2:45–3:15)
await hasta(165, 'propuesta')
await pulsar(lateral('Propuesta'), 0.9)
await esperarPantalla()
await pausa(3)
await desplazar(560, 4)
await pausa(3)
await desplazar(460, 3.5)
await pausa(2)
await pulsar(page.getByRole('tab', { name: 'Correo comercial' }), 1)
await pausa(5)

// ------------------------------------------------------------------ 8 · resumen con el coste total (3:15–3:30)
await hasta(195, 'resumen')
await pulsar(lateral('Resumen'), 0.9)
await esperarPantalla()
await pausa(1.5)
await haciaEl(page.getByText(/Coste total/).first(), 1.2, 0.5)  // el coste total del estudio, bien a la vista
await pausa(3)
await desplazar(300, 2.5)
await pausa(2)
await hasta(210, 'fin')

const video = page.video()
await page.close()
if (video) await video.saveAs(join(SALIDA, 'demo_preload.webm'))
await context.close()
await browser.close()
writeFileSync(join(SALIDA, 'marcas_tiempo.json'), JSON.stringify(marcas, null, 1))
console.log('vídeo:', join(SALIDA, 'demo_preload.webm'))
console.table(marcas)
