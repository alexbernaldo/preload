import { test, expect, type Page } from '@playwright/test'
import { mkdirSync } from 'node:fs'
import { join, resolve } from 'node:path'

/* Paso 3 editable, pestaña por defecto del prospecto, sin 409 durante la ejecución y archivar varios. Solo con FASE7=1 (app con servidor falso). */
const OUT = resolve(__dirname, 'capturas', 'fase7')
test.skip(!process.env.FASE7, 'solo con FASE7=1')
test.setTimeout(300000)

async function foto(page: Page, nombre: string) {
  await page.waitForLoadState('networkidle')
  await page.waitForTimeout(500)
  mkdirSync(OUT, { recursive: true })
  await page.screenshot({ animations: 'disabled', path: join(OUT, `${nombre}.png`), fullPage: true })
}

test('prospecto: paso 3 editable y sin 409', async ({ page, request }) => {
  const errores409: string[] = []
  page.on('response', (r) => { if (r.status() === 409) errores409.push(r.url()) })
  await page.goto('/proyectos/nuevo')
  await page.getByText('Prospecto (sin brief)').click()
  await page.getByRole('button', { name: 'Continuar al paso 2' }).click()
  await expect(page.getByPlaceholder('Un competidor por línea')).toBeVisible()
  await page.getByPlaceholder('Ej. Urbanika Dental').fill('International House Madrid')
  await page.getByPlaceholder('urbanikadental.example').fill('ihmadrid.example')
  await page.getByPlaceholder('Sector de la marca').fill('academias de idiomas')
  await page.getByPlaceholder('Valencia').fill('Madrid')
  await page.getByRole('button', { name: 'Continuar al paso 3' }).click()
  // la pestaña por defecto del prospecto es el estudio en vivo: sin pulsar nada ya se ven las marcas
  await expect(page.getByRole('button', { name: 'Proponer marcas' })).toBeVisible()
  await page.getByRole('button', { name: 'Proponer marcas' }).click()
  await expect(page.getByRole('region', { name: 'Marcas del estudio' })).toBeVisible({ timeout: 60000 })
  await page.getByLabel('Nueva marca', { exact: true }).fill('Casa Prueba')
  await page.getByRole('button', { name: 'Añadir marca' }).click()
  await expect(page.getByRole('button', { name: 'Quitar Casa Prueba' })).toBeVisible()
  await page.getByRole('button', { name: 'Quitar Casa Prueba' }).click()
  await page.getByRole('button', { name: 'Proponer banco' }).click()
  await expect(page.getByRole('region', { name: 'Banco de prompts' })).toBeVisible({ timeout: 60000 })
  await expect(page.getByRole('status').filter({ hasText: /consultas? · coste estimado/ })).toBeVisible({ timeout: 15000 })
  const antes = await page.getByRole('status').filter({ hasText: /consultas? · coste estimado/ }).innerText()
  await page.getByRole('checkbox', { name: /^Activar .*-PR-01$/ }).click()
  await expect.poll(async () => page.getByRole('status').filter({ hasText: /consultas? · coste estimado/ }).innerText(), { timeout: 15000 }).not.toBe(antes)
  await foto(page, 'paso-3-editable')
  await page.getByRole('button', { name: 'Continuar al paso 4' }).click()
  await page.getByText('Ejecutar del tirón').click()
  await page.waitForTimeout(800)
  const coste = page.getByRole('checkbox')
  if (await coste.count()) await coste.first().check()
  await page.getByRole('button', { name: 'Lanzar análisis' }).click()
  await page.waitForURL(/\/proyectos\/p_[^/]+$/, { timeout: 30000 })
  const id = page.url().split('/').pop()!
  await expect.poll(async () => (await (await request.get(`/api/projects/${id}/progress`)).json()).estado, { timeout: 240000, intervals: [2000] }).not.toBe('en_ejecucion')
  expect(errores409, errores409.join('\n')).toEqual([])
  await page.goto(`/proyectos/${id}/competencia`)
  await expect(page.getByText('Discrepancias entre la ficha y los datos')).toBeVisible()
  await foto(page, 'competencia-prospecto')
  await page.goto(`/proyectos/${id}/ficha`)
  await expect(page.getByText(/estimación orientativa/).first()).toBeVisible()
})

test('lista de proyectos: archivar varios', async ({ page, request }) => {
  const ids: string[] = []
  const sufijo = String(Date.now()).slice(-6)
  const [A, B, C] = [`Archivar A ${sufijo}`, `Archivar B ${sufijo}`, `Archivar C ${sufijo}`]
  for (const n of [A, B, C]) {
    const p = await (await request.post('/api/projects', { data: { nombre: n, tipo: 'cliente' } })).json()
    ids.push(p.id)
  }
  await page.goto('/')
  await page.getByRole('checkbox', { name: `Seleccionar ${A}` }).click()
  await page.getByRole('checkbox', { name: `Seleccionar ${B}` }).click()
  await foto(page, 'proyectos-seleccion')
  await page.getByRole('button', { name: 'Archivar 2 proyectos' }).click()
  await expect(page.getByText(A, { exact: true })).toHaveCount(0)
  await expect(page.getByText(C, { exact: true })).toBeVisible()
  await foto(page, 'proyectos-tras-archivar')
})
