import { fireEvent, render, screen } from '@testing-library/react'
import { BarraSeleccion } from '@/features/projects/BarraSeleccion'

const base = { visibles: 3, verArchivados: false, onSeleccionarTodos: () => {}, onLimpiar: () => {}, onArchivar: () => {} }

describe('BarraSeleccion', () => {
  it('sin selección solo ofrece seleccionar todos', () => {
    render(<BarraSeleccion {...base} seleccionados={0} />)
    expect(screen.getByRole('checkbox', { name: 'Seleccionar todos los visibles' })).not.toBeChecked()
    expect(screen.queryByRole('button', { name: /Archivar/ })).toBeNull()
  })

  it('con selección muestra cuántos hay, archiva y quita la selección', () => {
    const onArchivar = vi.fn()
    const onLimpiar = vi.fn()
    render(<BarraSeleccion {...base} seleccionados={2} onArchivar={onArchivar} onLimpiar={onLimpiar} />)
    expect(screen.getByRole('status')).toHaveTextContent('2 proyectos seleccionados')
    fireEvent.click(screen.getByRole('button', { name: 'Archivar 2 proyectos' }))
    expect(onArchivar).toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Quitar selección' }))
    expect(onLimpiar).toHaveBeenCalled()
  })

  it('en singular y con los archivados a la vista ofrece desarchivar', () => {
    render(<BarraSeleccion {...base} seleccionados={1} verArchivados />)
    expect(screen.getByRole('status')).toHaveTextContent('1 proyecto seleccionado')
    expect(screen.getByRole('button', { name: 'Desarchivar 1 proyecto' })).toBeInTheDocument()
  })

  it('seleccionar todos marca todos los visibles', () => {
    const onSeleccionarTodos = vi.fn()
    render(<BarraSeleccion {...base} seleccionados={0} onSeleccionarTodos={onSeleccionarTodos} />)
    fireEvent.click(screen.getByRole('checkbox', { name: 'Seleccionar todos los visibles' }))
    expect(onSeleccionarTodos).toHaveBeenCalledWith(true)
  })
})
