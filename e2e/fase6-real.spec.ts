import { test, expect, type Page } from '@playwright/test'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { join, resolve } from 'node:path'

/*
 * Fase 6 · paso c): el asistente real (proveedor real, sin servidor falso) con el brief de la academia de idiomas.
 * Banco recortado a 3 prompts (descubrimiento, comparación, decisión), 4 motores, 1 repetición, ejecución por pausas.
 * Solo con FASE6=1. Capturas en e2e/capturas/fase6/ (ignorada por git).
 */
const OUT = resolve(__dirname, 'capturas', 'fase6')
const BRIEF = (() => {
  const src = readFileSync(resolve(__dirname, '..', 'tests', 'api', 'brief_lingua.py'), 'utf-8')
  const ini = src.indexOf('BRIEF = """') + 11
  return src.slice(ini, src.indexOf('"""', ini))
})()
let n = 0
async function foto(page: Page, nombre: string) {
  await page.waitForLoadState('networkidle')
  await page.waitForTimeout(700)
  mkdirSync(OUT, { recursive: true })
  await page.screenshot({ animations: 'disabled', path: join(OUT, `${String(++n).padStart(2, '0')}-${nombre}.png`), fullPage: true })
}

test.skip(!process.env.FASE6, 'solo con FASE6=1')
test.setTimeout(900000)

test('c) asistente real hasta la primera pausa', async ({ page, request }) => {
  await page.goto('/proyectos/nuevo')
  await page.getByText('Cliente (tengo su brief)').click()
  await page.getByPlaceholder(/Ej\. Auditoría GEO/).fill('Auditoría GEO · Academia Lingua Turia')
  await page.getByRole('button', { name: 'Continuar al paso 2' }).click()
  await page.getByPlaceholder(/Pega aquí el texto del brief/).fill(BRIEF)
  await page.getByRole('button', { name: 'Interpretar texto' }).click()
  await expect(page.getByText(/Academia Lingua Turia/).first()).toBeVisible({ timeout: 90000 })
  await foto(page, 'paso-2-ficha')
  await page.getByRole('button', { name: 'Continuar al paso 3' }).click()
  await page.getByRole('button', { name: /Generar estudio en vivo/ }).click()
  await page.getByRole('button', { name: 'Proponer marcas' }).click()
  await expect(page.getByText(/marcas identificadas/)).toBeVisible({ timeout: 180000 })
  await foto(page, 'paso-3-marcas')
  await page.getByRole('button', { name: 'Proponer banco' }).click()
  await expect(page.getByText(/plantillas propuestas/)).toBeVisible({ timeout: 180000 })

  // Banco recortado por la API: un prompt genérico de descubrimiento, de comparación y de decisión
  const lista = (await (await request.get('/api/projects')).json()) as Array<{ id: string; nombre: string }>
  const id = lista.filter((p) => /Lingua Turia/.test(p.nombre)).map((p) => p.id).sort().pop()!
  const banco = (await (await request.get(`/api/projects/${id}/study/prompts`)).json()).prompts as Array<Record<string, string>>
  writeFileSync(join(OUT, 'banco-completo.json'), JSON.stringify(banco, null, 1))
  const ids = (process.env.PROMPTS ?? 'EDU-DG-01,EDU-CM-01,EDU-DF-03').split(',')
  const tres = banco.filter((p) => ids.includes(p.prompt_id))
  const put = await request.put(`/api/projects/${id}/study/prompts`, { data: { prompts: tres } })
  expect(put.status()).toBe(200)
  writeFileSync(join(OUT, 'banco-recortado.json'), JSON.stringify(tres, null, 1))

  await page.getByRole('combobox', { name: 'Repeticiones por consulta' }).selectOption('1')
  await page.getByRole('button', { name: /Rápido/ }).click()
  await page.getByRole('combobox', { name: 'Repeticiones por consulta' }).selectOption('1')
  await foto(page, 'paso-3-un-solo-rep')
  await page.getByRole('button', { name: 'Continuar al paso 4' }).click()
  await page.waitForTimeout(1500)
  const inst = await (await request.get(`/api/projects/${id}/study/prompts/instances`)).json()
  writeFileSync(join(OUT, 'instancias.json'), JSON.stringify(inst, null, 1))
  writeFileSync(join(OUT, 'proyecto.txt'), id)
  await foto(page, 'paso-4-coste-previsto')
  if (!process.env.LANZAR) return
  const coste = page.getByRole('checkbox')
  if (await coste.count()) await coste.first().check()
  await page.getByRole('button', { name: 'Lanzar análisis' }).click()
  await page.waitForURL(/\/proyectos\/p_[^/]+$/, { timeout: 60000 })
  await foto(page, 'en-ejecucion')
  await expect.poll(async () => (await (await request.get(`/api/projects/${id}/progress`)).json()).estado, { timeout: 780000, intervals: [3000] }).not.toBe('en_ejecucion')
  writeFileSync(join(OUT, 'estado-tras-pausa.json'), JSON.stringify(await (await request.get(`/api/projects/${id}/progress`)).json(), null, 1))
  await foto(page, 'primera-pausa')
})


test('c) análisis completo: aprobar cada punto de control y recorrer pantallas', async ({ page, request }) => {
  const id = readFileSync(join(OUT, 'proyecto.txt'), 'utf-8').trim()
  n = 20
  const rutas = ['ficha', 'competencia', 'hallazgos', 'plan']
  for (let i = 0; i < 4; i++) {
    const p = (await (await request.get(`/api/projects/${id}/progress`)).json()) as { estado: string }
    if (p.estado !== 'esperando_revision') break
    const pend = (await (await request.get(`/api/projects/${id}`)).json()).punto_control_pendiente as number | null
    const ruta = rutas[pend ?? i] ?? rutas[i]
    await page.goto(`/proyectos/${id}/${ruta}`)
    await foto(page, `punto-control-${pend}-${ruta}`)
    await page.getByRole('region', { name: /Punto de control/ }).getByRole('button', { name: 'Aprobar' }).click()
    await expect.poll(async () => (await (await request.get(`/api/projects/${id}/progress`)).json()).estado, { timeout: 600000, intervals: [3000] }).not.toBe('en_ejecucion')
  }
  const fin = await (await request.get(`/api/projects/${id}/progress`)).json()
  writeFileSync(join(OUT, 'estado-final.json'), JSON.stringify(fin, null, 1))
  for (const r of ['datos', 'diagnostico', 'competencia', 'hallazgos', 'plan', 'propuesta', 'calidad', 'ficha']) {
    await page.goto(`/proyectos/${id}/${r}`)
    await foto(page, `pantalla-${r}`)
  }
})

test('c) capturas finales del proyecto analizado', async ({ page, request }) => {
  const id = readFileSync(join(OUT, 'proyecto.txt'), 'utf-8').trim()
  n = 0
  for (const r of ['ficha', 'competencia', 'datos', 'diagnostico', 'hallazgos', 'plan', 'propuesta', 'calidad']) {
    await page.goto(`/proyectos/${id}/${r}`)
    await foto(page, r)
  }
  await page.goto(`/proyectos/${id}/datos`)
  await page.getByRole('row').nth(1).click()
  await page.waitForTimeout(1200)
  await foto(page, 'datos-cajon-ejecucion')
  await page.goto(`/proyectos/${id}/propuesta`)
  await page.getByRole('tab', { name: /Anexo de modelos/ }).click()
  await foto(page, 'propuesta-anexo-de-modelos')
  const texto = await page.locator('main').innerText()
  writeFileSync(join(OUT, 'texto-anexo.txt'), texto)
})
