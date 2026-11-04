import { render, screen } from '@testing-library/react'
import { MetadataAnnex } from '@/features/proposal/MetadataAnnex'
import { duelosOption, heatmapMotor, sinBusquedaOption } from '@/features/diagnosis/charts'
import { modelosPorMotor, motorConModelo } from '@/lib/motor'

const paleta = { marca: () => '#000', texto: '#111', fondo: '#fff', neutro: '#888', proyecto: '#00f', lider: '#f00' }
type Formatter = (p: unknown) => string
const tooltip = (opt: { tooltip?: unknown }) => (opt.tooltip as { formatter: Formatter }).formatter

describe('motorConModelo', () => {
  it('muestra «Motor · id-del-modelo» y solo el motor si no se conoce', () => {
    expect(motorConModelo('ChatGPT', 'openai/gpt-4o-mini')).toBe('ChatGPT · openai/gpt-4o-mini')
    expect(motorConModelo('ChatGPT', null)).toBe('ChatGPT')
    expect(motorConModelo('ChatGPT')).toBe('ChatGPT')
  })

  it('aplana los modelos de la API por motor', () => {
    expect(modelosPorMotor({ ChatGPT: ['a/uno', 'a/dos'], Claude: [] })).toEqual({ ChatGPT: 'a/uno, a/dos' })
    expect(modelosPorMotor(null)).toEqual({})
  })
})

describe('tooltips de los gráficos por motor', () => {
  const modelos = { ChatGPT: 'openai/gpt-4o-mini' }

  it('mapa de calor por motor', () => {
    const filas = [{ marca: 'Academia', motor: 'ChatGPT', tasa_aparicion: 0.4, n: 10 }]
    const html = tooltip(heatmapMotor(filas as never, paleta, modelos))({ value: [0, 0, 0.4], data: { tabla: 'T2', n: 10 } })
    expect(html).toContain('Academia · ChatGPT · openai/gpt-4o-mini')
  })

  it('sin modelo conocido se queda en el nombre del motor', () => {
    const filas = [{ marca: 'Academia', motor: 'ChatGPT', tasa_aparicion: 0.4, n: 10 }]
    const html = tooltip(heatmapMotor(filas as never, paleta))({ value: [0, 0, 0.4], data: { tabla: 'T2', n: 10 } })
    expect(html).toContain('Academia · ChatGPT<br/>')
  })

  it('duelos y ejecuciones sin búsqueda', () => {
    const duelos = [{ par: 'A vs B', marca_a: 'A', marca_b: 'B', motor: 'ChatGPT', n: 4, victorias_a: 2, victorias_b: 1, empates: 1, ganador: 'A' }]
    expect(tooltip(duelosOption(duelos as never, paleta, modelos))({ dataIndex: 0, seriesName: 'Empates', value: 1, data: { tabla: 'T8', n: 4 } })).toContain('A vs B · ChatGPT · openai/gpt-4o-mini · Empates')
    const sb = [{ motor: 'ChatGPT', n: 4, n_sin_busqueda: 1, n_con_busqueda: 3, '%sin_busqueda': 0.25 }]
    expect(tooltip(sinBusquedaOption(sb as never, paleta, modelos))({ name: 'ChatGPT', seriesName: 'Sin búsqueda', value: 0.25, data: { tabla: 'T12', n: 4 } })).toContain('ChatGPT · openai/gpt-4o-mini')
  })
})

describe('MetadataAnnex', () => {
  it('lista los asistentes con su modelo y los modelos de análisis', () => {
    render(<MetadataAnnex meta={{ ejecuciones: 304, motores: [{ motor: 'Claude', modelos: ['anthropic/claude-haiku-4.5'] }], modelos: [{ rol: 'Redacción de la propuesta', modelo: 'anthropic/claude-sonnet-4.5' }] }} />)
    expect(screen.getByText('Claude · anthropic/claude-haiku-4.5')).toBeInTheDocument()
    expect(screen.getByText('anthropic/claude-sonnet-4.5')).toBeInTheDocument()
    expect(screen.getByText(/304 ejecuciones/)).toBeInTheDocument()
  })
})

describe('MetadataAnnex · búsqueda web', () => {
  it('indica la búsqueda de cada asistente y la limitación metodológica', () => {
    render(<MetadataAnnex meta={{ ejecuciones: 12, modelos: [], limitacion_busqueda: 'Limitación metodológica: fuentes de un buscador externo.', motores: [
      { motor: 'ChatGPT', modelos: ['openai/gpt-6.1-terra'], busqueda: 'Búsqueda externa · Parallel (modo fast) · 3 resultados' },
      { motor: 'Perplexity', modelos: ['perplexity/sonar'], busqueda: 'Búsqueda nativa del asistente' },
    ] }} />)
    expect(screen.getByText(/ChatGPT · openai\/gpt-6.1-terra · Búsqueda externa · Parallel \(modo fast\) · 3 resultados/)).toBeInTheDocument()
    expect(screen.getByText(/Perplexity · perplexity\/sonar · Búsqueda nativa del asistente/)).toBeInTheDocument()
    expect(screen.getByText(/Limitación metodológica/)).toBeInTheDocument()
  })
})
