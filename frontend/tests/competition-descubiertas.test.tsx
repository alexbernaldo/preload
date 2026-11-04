import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { DescubiertasLista } from '@/features/competition/DescubiertasPanel'

const candidatas = [
  { nombre: 'TEC School of English', apariciones: 3, motores: ['ChatGPT', 'Claude', 'Gemini'], dominio: 'tec-english.es', evidencia_ids: ['EJ-0009', 'EJ-0010', 'EJ-0012'] },
  { nombre: 'Cambly', apariciones: 1, motores: ['Gemini'], dominio: null, evidencia_ids: ['EJ-0002'] },
]

describe('DescubiertasLista', () => {
  it('muestra apariciones y enlace a la evidencia, y añade solo las marcas elegidas', () => {
    const onAnadir = vi.fn()
    render(<MemoryRouter><DescubiertasLista id="p_1" candidatas={candidatas} onAnadir={onAnadir} /></MemoryRouter>)
    expect(screen.getByText('TEC School of English')).toBeInTheDocument()
    expect(screen.getAllByRole('link', { name: 'Ver respuestas' })[0]).toHaveAttribute('href', '/proyectos/p_1/datos?ids=EJ-0009,EJ-0010,EJ-0012')
    const boton = screen.getByRole('button', { name: /Añadir al estudio y recalcular/ })
    expect(boton).toBeDisabled()
    fireEvent.click(screen.getByRole('checkbox', { name: 'Añadir TEC School of English' }))
    fireEvent.click(screen.getByRole('button', { name: /Añadir al estudio y recalcular \(1\)/ }))
    expect(onAnadir).toHaveBeenCalledWith(['TEC School of English'])
  })

  it('muestra el aviso cuando el filtro del modelo falla', () => {
    render(<MemoryRouter><DescubiertasLista id="p_1" candidatas={candidatas} aviso="No se ha podido filtrar con el modelo" onAnadir={() => {}} /></MemoryRouter>)
    expect(screen.getByRole('alert')).toHaveTextContent('No se ha podido filtrar con el modelo')
  })

  it('sin candidatas lo dice', () => {
    render(<MemoryRouter><DescubiertasLista id="p_1" candidatas={[]} onAnadir={() => {}} /></MemoryRouter>)
    expect(screen.getByText(/no han recomendado marcas nuevas/)).toBeInTheDocument()
  })
})
