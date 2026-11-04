import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { SinApariciones } from '@/features/diagnosis/SinApariciones'

describe('SinApariciones', () => {
  it('explica el estado, no muestra líder ni puesto y remite a Competencia', () => {
    render(<MemoryRouter><SinApariciones projectId="p_1" /></MemoryRouter>)
    expect(screen.getByText('Ninguna de las marcas monitorizadas aparece en las respuestas')).toBeInTheDocument()
    expect(screen.queryByText(/Líder/)).toBeNull()
    expect(screen.queryByText(/Puesto/)).toBeNull()
    expect(screen.getByRole('link', { name: 'Competencia' })).toHaveAttribute('href', '/proyectos/p_1/competencia')
  })
})
