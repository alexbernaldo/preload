import { render, screen } from '@testing-library/react'
import { consistenciaOption, heatmapCiudad, MUESTRA_PEQUENA } from '@/features/diagnosis/charts'
import { ESPECIFICACIONES } from '@/features/diagnosis/especificaciones'
import { PanelGrafico } from '@/features/diagnosis/panels'
import { formatScore } from '@/lib/format'

const paleta = { marca: () => '#000', texto: '#111', fondo: '#fff', neutro: '#888', proyecto: '#00f', lider: '#f00' }
type Formatter = (p: unknown) => string
const tooltip = (opt: { tooltip?: unknown }) => (opt.tooltip as { formatter: Formatter }).formatter

describe('formato del score', () => {
  it('siempre con dos decimales y coma', () => {
    expect(formatScore(27.97)).toBe('27,97')
    expect(formatScore(28)).toBe('28,00')
    expect(formatScore(23.6)).toBe('23,60')
  })
})

describe('gráficos por ciudad', () => {
  const filas = (n: number) => [{ marca: 'Academia', ciudad: 'Valencia', tasa_aparicion: 0.75, n }]

  it('marcan «muestra pequeña» en el tooltip cuando n < 20', () => {
    const html = (n: number) => tooltip(heatmapCiudad(filas(n) as never, paleta))({ value: [0, 0, 0.75], data: { tabla: 'T4', n } })
    expect(html(8)).toContain('muestra pequeña')
    expect(html(MUESTRA_PEQUENA)).not.toContain('muestra pequeña')
  })

  it('con una sola ciudad no hay mapa: datos, aviso y chip de muestra pequeña', () => {
    const spec = ESPECIFICACIONES.find((s) => s.tabla === 'T4')!
    const { container } = render(<PanelGrafico spec={spec} filas={filas(8)} paleta={paleta} marcaProyecto="Academia" />)
    expect(screen.getByRole('note')).toHaveTextContent('solo tiene una ciudad')
    expect(screen.getByText(/Muestra pequeña/)).toBeInTheDocument()
    expect(screen.getByText('8 · muestra pequeña')).toBeInTheDocument()
    expect(container.querySelector('canvas')).toBeNull()
  })
})

describe('consistencia entre repeticiones', () => {
  it('deja margen a la derecha para que no se recorte «100,0 %»', () => {
    const opt = consistenciaOption([{ marca: 'A', n: 10, '%consolidada': 0.3, '%azar': 0.3, '%ausente': 0.4 }] as never, paleta) as { grid: { right: number } }
    expect(opt.grid.right).toBeGreaterThanOrEqual(32)
  })
})
