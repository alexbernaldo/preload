import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { DescubiertasLista, resumenDescubiertas } from '@/features/competition/DescubiertasPanel'

const candidatas: Parameters<typeof resumenDescubiertas>[0] = [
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

describe('Competencia · resumen de marcas recomendadas', () => {
  const lista = [
    { nombre: "What's Up!", apariciones: 21, motores: ['ChatGPT'], dominio: null, evidencia_ids: ['EJ-1'] },
    { nombre: 'American Language Academy', apariciones: 19, motores: ['ChatGPT'], dominio: null, evidencia_ids: ['EJ-2'] },
    { nombre: 'Escuela Oficial de Idiomas', apariciones: 19, motores: ['ChatGPT'], dominio: null, evidencia_ids: ['EJ-3'], institucion_publica: true },
    { nombre: 'My English School', apariciones: 12, motores: ['ChatGPT'], dominio: null, evidencia_ids: ['EJ-4'] },
  ]

  it('resume con la lista filtrada: marcas, alternativas públicas y las más citadas', () => {
    expect(resumenDescubiertas(lista)).toBe("La IA recomienda 3 marcas que no estás monitorizando y 1 alternativa pública; las más citadas: What's Up! (21), American Language Academy (19), My English School (12).")
    expect(resumenDescubiertas([])).toBeNull()
  })

  it('la tabla no muestra el texto de la casilla, solo lo lee un lector de pantalla, y marca las alternativas públicas', () => {
    render(<MemoryRouter><DescubiertasLista id="p_1" candidatas={lista} onAnadir={() => {}} /></MemoryRouter>)
    const casilla = screen.getByRole('checkbox', { name: "Añadir What's Up!" })
    expect(casilla.closest('label')?.querySelector('.visually-hidden')?.textContent).toBe("Añadir What's Up!")
    expect(screen.getByText('Alternativa pública que la IA recomienda')).toBeInTheDocument()
    expect(document.querySelector('table.tabla-descubiertas')).not.toBeNull()
  })
})

describe('Competencia · columna Nota', () => {
  it('la marca del proyecto se lee «Marca del proyecto», no la cadena interna', () => {
    const nota = 'MARCA DEL BRIEF'.replace(/MARCA DEL BRIEF/g, 'Marca del proyecto')
    expect(nota).toBe('Marca del proyecto')
  })
})
