import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { Seal } from '@/features/proposal/Seal'
import type { ReviewSeal } from '@/features/proposal/api'

const base: ReviewSeal = { cifras_verificadas: 51, cifras_no_trazables: 0, incidencias_normativas: 0, entidades_fuera_catalogo: 0, aprobado: true, incidencias: [] }
const menor = { tipo: 'cifra_no_trazable', texto: 'puesto 4 de 6', sugerencia: 'Indicar el criterio', bloqueante: false }
const bloqueante = { tipo: 'promesa_resultado', texto: 'garantizamos resultados', sugerencia: '', bloqueante: true }

describe('Sello del revisor', () => {
  it('pliega las observaciones menores en un desplegable cerrado', () => {
    const { container } = render(<Seal seal={{ ...base, incidencias: [menor, { ...menor, texto: 'otra' }] }} />)
    expect(screen.getByText('2 observaciones menores del revisor')).toBeInTheDocument()
    expect(container.querySelector('details')).not.toHaveAttribute('open')
  })
  it('deja siempre visibles las que bloquean, fuera del desplegable', () => {
    const { container } = render(<Seal seal={{ ...base, aprobado: false, incidencias: [menor, bloqueante] }} />)
    expect(screen.getByText('1 observación menor del revisor')).toBeInTheDocument()
    const visible = screen.getByText('garantizamos resultados')
    expect(visible.closest('details')).toBeNull()
    expect(container.querySelector('details')).not.toHaveAttribute('open')
  })
  it('sin observaciones no pinta desplegable', () => {
    const { container } = render(<Seal seal={base} />)
    expect(container.querySelector('details')).toBeNull()
  })
})
