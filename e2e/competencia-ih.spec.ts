import { test, expect } from '@playwright/test'
import { mkdirSync } from 'node:fs'
import { join, resolve } from 'node:path'

/* Competencia de un proyecto con marcas recomendadas (International House Madrid). Solo con COMPETENCIA=<id del proyecto>. */
const OUT = resolve(__dirname, 'capturas', 'fase8')
const ID = process.env.COMPETENCIA
test.skip(!ID, 'solo con COMPETENCIA=<id>')

for (const ancho of [1280, 820]) {
  test(`competencia a ${ancho} px`, async ({ page }) => {
    await page.setViewportSize({ width: ancho, height: 900 })
    await page.goto(`/proyectos/${ID}/competencia`)
    await expect(page.getByRole('heading', { name: 'Marcas recomendadas que no estás monitorizando' })).toBeVisible({ timeout: 30000 })
    await expect(page.locator('table.tabla-descubiertas tbody tr').first()).toBeVisible()
    await page.waitForLoadState('networkidle')
    // la pantalla ya no está en mitad de la animación de entrada: todo opaco y sin animaciones en curso
    await expect.poll(() => page.evaluate(() => Array.from(document.querySelectorAll('.main > *')).every((e) => getComputedStyle(e).opacity === '1' && e.getAnimations().length === 0))).toBe(true)
    mkdirSync(OUT, { recursive: true })
    await page.screenshot({ animations: 'disabled', path: join(OUT, `competencia-${ancho}-completa.png`), fullPage: true })
    await page.locator('#marcas-recomendadas').screenshot({ animations: 'disabled', path: join(OUT, `competencia-${ancho}-tabla.png`) })
    await page.locator('section, div').filter({ has: page.getByTestId('resumen-descubiertas') }).first().screenshot({ animations: 'disabled', path: join(OUT, `competencia-${ancho}-discrepancias.png`) })

    // 1. discrepancias: resumen filtrado y nada de la lista heurística
    const resumen = page.getByTestId('resumen-descubiertas')
    await expect(resumen).toContainText('La IA recomienda 22 marcas que no estás monitorizando')
    await expect(resumen).toContainText("What's Up! (21)")
    await expect(resumen.getByRole('link', { name: 'Ver la tabla de marcas recomendadas' })).toHaveAttribute('href', '#marcas-recomendadas')
    await expect(page.getByText(/marcas candidatas fuera de catálogo/)).toHaveCount(0)
    await expect(page.getByText('A favor', { exact: true })).toHaveCount(0)

    // 2. tabla: la casilla no lleva texto visible y ningún nombre se sale de su celda ni pisa la columna siguiente
    const tabla = page.locator('table.tabla-descubiertas')
    const etiquetas = await tabla.locator('label.check span').evaluateAll((els) => els.map((e) => { const r = e.getBoundingClientRect(); return r.width * r.height }))
    expect(etiquetas.every((a) => a <= 1)).toBe(true)
    const solapes = await tabla.locator('tbody tr').evaluateAll((filas) => filas.flatMap((tr) => {
      const celdas = Array.from(tr.querySelectorAll('td'))
      return celdas.flatMap((td, i) => {
        const r = td.getBoundingClientRect()
        const desborda = td.scrollWidth > td.clientWidth + 1
        const pisa = i + 1 < celdas.length && r.right > celdas[i + 1]!.getBoundingClientRect().left + 1
        return desborda || pisa ? [`${tr.textContent?.slice(0, 40)} · columna ${i}`] : []
      })
    }))
    expect(solapes, solapes.join('\n')).toEqual([])
    const sep = await tabla.locator('tbody tr').first().locator('td').evaluateAll((tds) => {
      const a = tds[3]!.getBoundingClientRect(), b = tds[4]!.getBoundingClientRect()
      const ta = tds[3]!.querySelector('*') ?? tds[3]!
      const padDer = parseFloat(getComputedStyle(tds[3]!).paddingRight)
      return { huecoEntreColumnas: b.left - a.right, relleno: padDer }
    })
    expect(sep.relleno).toBeGreaterThanOrEqual(12)
  })
}
