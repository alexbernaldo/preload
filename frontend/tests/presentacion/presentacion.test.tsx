import { render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { CalidadProtegida } from '@/features/quality/routes'

const estado = vi.hoisted(() => ({ presentacion: false, pendiente: false }))
vi.mock('@/api/hooks', () => ({
  useSettings: () => ({ data: estado.pendiente ? undefined : { modo_presentacion: estado.presentacion }, isPending: estado.pendiente }),
}))
vi.mock('@/features/quality/CalidadytrazasPage', () => ({ default: () => <p>Pantalla técnica de trazas</p> }))

function ir() {
  return render(
    <MemoryRouter initialEntries={['/proyectos/p1/calidad']}>
      <Routes>
        <Route path="/proyectos/:id/calidad" element={<CalidadProtegida />} />
        <Route path="/proyectos/:id" element={<p>Resumen del proyecto</p>} />
      </Routes>
    </MemoryRouter>,
  )
}

describe('Calidad y trazas en modo presentación', () => {
  it('sin modo presentación se muestra la pantalla', () => {
    estado.presentacion = false; estado.pendiente = false
    ir()
    expect(screen.getByText('Pantalla técnica de trazas')).toBeInTheDocument()
  })

  it('con modo presentación un enlace directo vuelve al Resumen', () => {
    estado.presentacion = true; estado.pendiente = false
    ir()
    expect(screen.getByText('Resumen del proyecto')).toBeInTheDocument()
    expect(screen.queryByText('Pantalla técnica de trazas')).toBeNull()
  })

  it('mientras se cargan los ajustes no enseña la pantalla técnica', () => {
    estado.pendiente = true
    ir()
    expect(screen.queryByText('Pantalla técnica de trazas')).toBeNull()
  })
})
