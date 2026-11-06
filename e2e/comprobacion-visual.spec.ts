import { test, expect, type Page } from '@playwright/test'
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { join, resolve } from 'node:path'

/*
 * Comprobación visual sin red: recorre el proyecto del kit y un proyecto de otro sector (academia de idiomas, creado
 * con el asistente y un estudio en vivo contra el servidor falso) y guarda capturas en e2e/capturas/ (ignorada por git).
 * No arregla nada: deja un informe.json con lo que detecta de forma automática.
 */

const CAPTURAS = resolve(__dirname, 'capturas')
const BRIEF = (() => {
  const src = readFileSync(resolve(__dirname, '..', 'tests', 'api', 'brief_lingua.py'), 'utf-8')
  const ini = src.indexOf('BRIEF = """') + 11
  return src.slice(ini, src.indexOf('"""', ini))
})()

const PROHIBIDAS = /\b(mock|demo|referencia|reference)\b/i
const DEL_KIT = /alborada|valdecruz|vistalia|tramuntana|nítida|oftalm|refractiv|catarat|miop|clínica|sanitari|paciente|m[eé]dic[oa]/i
const VACIOS = /Sin (gráficos|datos|resultados|traza|secciones)|Todavía no|No hay |no tiene datos|no se muestran/i

interface Hallazgo { proyecto: string; pantalla: string; captura: string; url: string; consola: string[]; apiConError: string[]; prohibidas: string[]; restosDelKit: string[]; truncados: string[]; vacios: string[]; graficos: number }
const informe: Hallazgo[] = []

async function ver(page: Page, proyecto: string, pantalla: string, ruido: { consola: string[]; api: string[] }, restosDelKit = false) {
  await page.waitForLoadState('networkidle')
  await page.waitForTimeout(900)
  mkdirSync(join(CAPTURAS, proyecto), { recursive: true })
  const captura = `${proyecto}/${String(informe.filter((h) => h.proyecto === proyecto).length + 1).padStart(2, '0')}-${pantalla}.png`
  await page.screenshot({ animations: 'disabled', path: join(CAPTURAS, captura), fullPage: true })
  const datos = await page.evaluate(() => {
    const texto = document.body.innerText
    const truncados = [...document.querySelectorAll<HTMLElement>('body *')]
      .filter((el) => el.children.length === 0 && el.scrollWidth > el.clientWidth + 1 && getComputedStyle(el).overflowX !== 'visible' && el.textContent?.trim())
      .map((el) => el.textContent!.trim().slice(0, 80))
    return { texto, truncados: [...new Set(truncados)].slice(0, 12), graficos: document.querySelectorAll('canvas, svg[role="img"], [role="img"] canvas').length }
  })
  const unico = (re: RegExp) => [...new Set([...datos.texto.matchAll(new RegExp(re.source, re.flags.includes('g') ? re.flags : re.flags + 'g'))].map((m) => m[0]))]
  informe.push({
    proyecto, pantalla, captura, url: page.url(), consola: [...ruido.consola], apiConError: [...ruido.api],
    prohibidas: unico(PROHIBIDAS), restosDelKit: restosDelKit ? unico(DEL_KIT) : [], truncados: datos.truncados,
    vacios: unico(VACIOS), graficos: datos.graficos,
  })
  ruido.consola.length = 0
  ruido.api.length = 0
}

/** Navegación dentro de la SPA, sin recarga: el servidor no devuelve index.html en las rutas internas (ver `enlaceDirecto`). */
async function ir(page: Page, ruta: string) {
  await page.evaluate((r) => { history.pushState({}, '', r); window.dispatchEvent(new PopStateEvent('popstate')) }, ruta)
}

function vigilar(page: Page) {
  const ruido = { consola: [] as string[], api: [] as string[] }
  page.on('console', (m) => { if (m.type() === 'error') ruido.consola.push(m.text().slice(0, 300)) })
  page.on('pageerror', (e) => ruido.consola.push(`pageerror: ${e.message.slice(0, 300)}`))
  page.on('response', (r) => { if (r.url().includes('/api/') && r.status() >= 400) ruido.api.push(`${r.status()} ${r.request().method()} ${r.url().replace(/^https?:\/\/[^/]+/, '')}`) })
  return ruido
}

const PANTALLAS: [string, string][] = [
  ['resumen', ''], ['ficha', '/ficha'], ['datos', '/datos'], ['diagnostico', '/diagnostico'], ['competencia', '/competencia'],
  ['hallazgos', '/hallazgos'], ['plan', '/plan'], ['propuesta', '/propuesta'], ['calidad', '/calidad'],
]

async function recorrer(page: Page, proyecto: string, id: string, ruido: { consola: string[]; api: string[] }, restos: boolean) {
  for (const [nombre, ruta] of PANTALLAS) {
    await ir(page, `/proyectos/${id}${ruta}`)
    await ver(page, proyecto, nombre, ruido, restos)
    if (nombre === 'datos') {
      await page.reload()  // F5 en una ruta interna
      await expect(page.getByRole('heading', { name: 'Datos del estudio' })).toBeVisible()
      const fila = page.locator('tbody tr').first()
      await fila.waitFor({ timeout: 15000 }).catch(() => undefined)
      if (await fila.count()) {
        await fila.click()
        await page.waitForTimeout(500)
        await ver(page, proyecto, 'datos-detalle-ejecucion', ruido, restos)
        await page.keyboard.press('Escape')
      }
    }
    if (nombre === 'diagnostico') {
      const asistida = page.getByRole('button', { name: 'Asistida' })
      if (await asistida.count()) {
        await asistida.first().click()
        await ver(page, proyecto, 'diagnostico-asistida', ruido, restos)
      }
    }
    if (nombre === 'propuesta') {
      const anexo = page.getByRole('tab', { name: /Anexo de modelos/ })
      if (await anexo.count()) {
        await anexo.click()
        await ver(page, proyecto, 'propuesta-anexo-de-modelos', ruido, restos)
      } else {
        informe.push({ proyecto, pantalla: 'propuesta-anexo-de-modelos', captura: '(no hay pestaña «Anexo de modelos»)', url: page.url(), consola: [], apiConError: [], prohibidas: [], restosDelKit: [], truncados: [], vacios: ['SIN PESTAÑA ANEXO'], graficos: 0 })
      }
    }
  }
  await ir(page, '/ajustes')
  await ver(page, proyecto, 'ajustes', ruido, false)
}

test.describe.configure({ mode: 'serial' })
test.setTimeout(420000)
test.use({ actionTimeout: 30000 })
// CHROMIUM_PATH permite usar un Chromium ya instalado cuando la versión descargada de Playwright no coincide.
test.use({ viewport: { width: 1440, height: 900 }, launchOptions: process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {} })

test('enlace directo a una ruta interna', async ({ page }) => {
  const ruido = vigilar(page)
  const r = await page.goto('/ajustes')
  await ver(page, 'enlace-directo', 'recarga-de-/ajustes', ruido)
  informe[informe.length - 1].vacios.push(`HTTP ${r?.status()} al abrir /ajustes directamente (recargar o compartir un enlace interno)`)
  expect(r?.status()).toBe(200)
  await expect(page.getByRole('heading', { name: 'Ajustes' })).toBeVisible()
})

test('proyecto del kit', async ({ page, request }) => {
  const ruido = vigilar(page)
  const proyectos = await (await request.get('/api/projects')).json()
  const kit = proyectos.find((p: { nombre: string }) => p.nombre.includes('Alborada'))
  expect(kit, 'proyecto de ejemplo del kit').toBeTruthy()
  await page.goto('/')
  await ver(page, 'kit', 'lista-de-proyectos', ruido)
  await recorrer(page, 'kit', kit.id, ruido, false)
})

test('proyecto de otro sector creado con el asistente', async ({ page, request }) => {
  const ruido = vigilar(page)
  await page.goto('/')
  await ir(page, '/proyectos/nuevo')
  await ver(page, 'academia', 'asistente-paso-1', ruido, true)
  await page.getByText('Cliente (tengo su brief)').click()
  await page.getByPlaceholder(/Ej\. Auditoría GEO/).fill('Auditoría GEO · Academia Lingua Turia')
  await page.getByRole('button', { name: 'Continuar al paso 2' }).click()
  await page.getByPlaceholder(/Pega aquí el texto del brief/).fill(BRIEF)
  await page.getByRole('button', { name: 'Interpretar texto' }).click()
  await expect(page.getByText(/Academia Lingua Turia/).first()).toBeVisible({ timeout: 20000 })
  await ver(page, 'academia', 'asistente-paso-2', ruido, true)
  await page.getByRole('button', { name: 'Continuar al paso 3' }).click()
  await page.getByRole('button', { name: /Generar estudio en vivo/ }).click()
  await page.getByRole('button', { name: 'Proponer marcas' }).click()
  await expect(page.getByText(/marcas identificadas/)).toBeVisible({ timeout: 60000 })
  await page.getByRole('button', { name: 'Proponer banco' }).click()
  await expect(page.getByText(/plantillas propuestas/)).toBeVisible({ timeout: 60000 })
  await page.getByRole('button', { name: /Rápido/ }).click()
  await ver(page, 'academia', 'asistente-paso-3-estudio-en-vivo', ruido, true)
  await page.getByRole('button', { name: 'Continuar al paso 4' }).click()
  await page.getByText('Ejecutar del tirón').click()
  await page.waitForTimeout(800)
  const coste = page.getByRole('checkbox')
  if (await coste.count()) await coste.first().check()
  await ver(page, 'academia', 'asistente-paso-4-lanzamiento', ruido, true)
  await page.getByRole('button', { name: 'Lanzar análisis' }).click()
  await page.waitForURL(/\/proyectos\/p_[^/]+$/, { timeout: 30000 })
  const id = page.url().split('/').pop()!
  await page.waitForTimeout(1500)
  await ver(page, 'academia', 'en-ejecucion', ruido, true)
  await expect.poll(async () => (await (await request.get(`/api/projects/${id}/progress`)).json()).estado, { timeout: 360000, intervals: [2000] }).not.toBe('en_ejecucion')
  const final = (await (await request.get(`/api/projects/${id}/progress`)).json()).estado
  writeFileSync(join(CAPTURAS, 'academia-estado-final.txt'), final)
  await recorrer(page, 'academia', id, ruido, true)
})

test('resultados de un proyecto ya analizado (ACADEMIA_ID)', async ({ page }) => {
  test.skip(!process.env.ACADEMIA_ID, 'sin ACADEMIA_ID')
  const ruido = vigilar(page)
  await page.goto('/')
  await recorrer(page, 'academia-resultados', process.env.ACADEMIA_ID!, ruido, true)
})

test('modo presentación oculta la clave, la ruta de datos y Calidad y trazas', async ({ page, request }) => {
  const ruido = vigilar(page)
  const proyectos = await (await request.get('/api/projects')).json()
  const kit = proyectos.find((p: { nombre: string }) => p.nombre.includes('Alborada'))
  await page.goto('/ajustes')
  await expect(page.getByText(/Clave activa configurada \(/)).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Carpeta de datos' })).toBeVisible()
  await ver(page, 'presentacion', 'ajustes-antes', ruido)
  await page.getByRole('checkbox', { name: /Activar para grabar o proyectar/ }).click()
  await expect(page.getByRole('checkbox', { name: /Activar para grabar o proyectar/ })).toBeChecked()
  await expect(page.getByText(/Clave activa configurada\./)).toBeVisible()  // sin máscara entre paréntesis
  await expect(page.getByRole('heading', { name: 'Carpeta de datos' })).toHaveCount(0)
  await ver(page, 'presentacion', 'ajustes-activado', ruido)
  await ir(page, `/proyectos/${kit.id}`)
  await expect(page.getByRole('link', { name: 'Calidad y trazas' })).toHaveCount(0)
  await ver(page, 'presentacion', 'resumen-sin-calidad', ruido)
  await page.goto(`/proyectos/${kit.id}/calidad`)  // enlace directo a la pantalla oculta
  await expect(page).toHaveURL(new RegExp(`/proyectos/${kit.id}$`))
  const ajustes = await (await request.get('/api/settings')).text()
  expect(ajustes).not.toContain('clave-falsa'); expect(ajustes).not.toContain('Users')
  await ir(page, '/ajustes')
  await page.getByRole('checkbox', { name: /Activar para grabar o proyectar/ }).click()  // se deja como estaba
  await expect(page.getByRole('heading', { name: 'Carpeta de datos' })).toBeVisible()
})

test.afterAll(() => {
  mkdirSync(CAPTURAS, { recursive: true })
  const ruta = join(CAPTURAS, 'informe.json')
  const previo: Hallazgo[] = existsSync(ruta) ? JSON.parse(readFileSync(ruta, 'utf-8')) : []
  const nuevos = new Set(informe.map((h) => h.proyecto))
  writeFileSync(ruta, JSON.stringify([...previo.filter((h) => !nuevos.has(h.proyecto)), ...informe], null, 2))
})
