import { test, expect, type Page } from '@playwright/test'
import { mkdirSync, writeFileSync } from 'node:fs'
import { join, resolve } from 'node:path'

/*
 * Modo prospecto de punta a punta en la interfaz, sin red (servidor falso de OpenRouter, make app-visual):
 * ficha mínima sin brief, propuesta de competidores, banco, estudio, gancho, 3 hallazgos, 3 acciones y correo.
 * Solo con PROSPECTO=1. Deja un informe en e2e/capturas/prospecto/informe.json.
 */
const OUT = resolve(__dirname, 'capturas', 'prospecto')
test.skip(!process.env.PROSPECTO, 'solo con PROSPECTO=1')
test.setTimeout(600000)

let n = 0
async function foto(page: Page, nombre: string) {
  await page.waitForLoadState('networkidle')
  await page.waitForTimeout(600)
  mkdirSync(OUT, { recursive: true })
  await page.screenshot({ animations: 'disabled', path: join(OUT, `${String(++n).padStart(2, '0')}-${nombre}.png`), fullPage: true })
}

test('prospecto de punta a punta', async ({ page, request }) => {
  const consola: string[] = []
  page.on('console', (m) => { if (m.type() === 'error') consola.push(m.text()) })
  const informe: Record<string, unknown> = {}

  await page.goto('/proyectos/nuevo')
  await page.getByText('Prospecto (sin brief)').click()
  await foto(page, 'paso-1')
  await page.getByRole('button', { name: 'Continuar al paso 2' }).click()
  await page.getByPlaceholder('Ej. Urbanika Dental').fill('Escuela Mediterránea de Idiomas')
  await page.getByPlaceholder('urbanikadental.example').fill('escuelamediterranea.example')
  await page.getByPlaceholder('Sector de la marca').fill('academias de idiomas')
  await page.getByPlaceholder('Valencia').fill('Valencia')
  await foto(page, 'paso-2-ficha-minima')
  await page.getByRole('button', { name: 'Continuar al paso 3' }).click()
  await page.getByRole('button', { name: /Generar estudio en vivo/ }).click()
  await page.getByRole('button', { name: 'Proponer marcas' }).click()
  await expect(page.getByText(/marcas identificadas/)).toBeVisible({ timeout: 60000 })
  await foto(page, 'paso-3-marcas')
  await page.getByRole('button', { name: 'Proponer banco' }).click()
  await expect(page.getByText(/plantillas propuestas/)).toBeVisible({ timeout: 60000 })
  await page.getByRole('button', { name: /Rápido/ }).click()
  await foto(page, 'paso-3-banco-y-tamano')
  await page.getByRole('button', { name: 'Continuar al paso 4' }).click()
  await page.getByText('Ejecutar del tirón').click()
  await page.waitForTimeout(800)
  const coste = page.getByRole('checkbox')
  if (await coste.count()) await coste.first().check()
  await foto(page, 'paso-4-lanzamiento')
  await page.getByRole('button', { name: 'Lanzar análisis' }).click()
  await page.waitForURL(/\/proyectos\/p_[^/]+$/, { timeout: 30000 })
  const id = page.url().split('/').pop()!
  await expect.poll(async () => (await (await request.get(`/api/projects/${id}/progress`)).json()).estado, { timeout: 420000, intervals: [2000] }).not.toBe('en_ejecucion')
  const prog = await (await request.get(`/api/projects/${id}/progress`)).json()
  informe.estado = prog.estado
  informe.pasos = prog.pasos.map((p: { id: string; estado: string; error: string | null }) => `${p.id}:${p.estado}${p.error ? ` (${p.error})` : ''}`)

  const prop = await (await request.get(`/api/projects/${id}/proposal`)).json()
  informe.modo = prop.modo
  informe.secciones = prop.secciones?.map((s: { titulo: string }) => s.titulo)
  informe.correo = prop.correo ? { asunto: prop.correo.asunto, palabras: prop.correo.cuerpo.trim().split(/\s+/).length } : null
  const hallazgos = await (await request.get(`/api/projects/${id}/findings`)).json()
  const plan = await (await request.get(`/api/projects/${id}/plan`)).json()
  informe.hallazgos = hallazgos.length
  informe.acciones = plan.plan?.acciones?.length ?? null
  const texto = (prop.secciones ?? []).map((s: { markdown: string }) => s.markdown).join('\n')
  informe.menciona_sintetico = /sint[eé]tic/i.test(texto)
  informe.sello = prop.sello && { aprobado: prop.sello.aprobado, incidencias: prop.sello.incidencias?.length }
  informe.anexo = prop.metadatos

  for (const r of ['', '/ficha', '/datos', '/competencia', '/diagnostico', '/hallazgos', '/plan', '/propuesta']) {
    await page.goto(`/proyectos/${id}${r}`)
    await foto(page, `pantalla-${r.replace('/', '') || 'resumen'}`)
  }
  informe.consola = consola
  writeFileSync(join(OUT, 'informe.json'), JSON.stringify(informe, null, 1))
})
