import { fireEvent, render, screen } from '@testing-library/react'
import { BancoEditor, MarcasEditor, ResumenConsultas, type MarcaEstudio, type PlantillaEstudio } from '@/features/wizard/EditoresEstudio'

const marcas: MarcaEstudio[] = [
  { nombre: 'Academia Lingua Turia', nivel: 'foco', rol: 'MARCA DEL BRIEF', dominio: 'lt.example', alias: [] },
  { nombre: 'Escuela Babel', nivel: 'foco', rol: 'competidor declarado', dominio: 'babel.example', alias: [] },
]

describe('MarcasEditor', () => {
  it('cambia el rol, añade y quita marcas, pero no deja quitar la del proyecto', () => {
    const onChange = vi.fn()
    render(<MarcasEditor marcas={marcas} onChange={onChange} />)
    expect(screen.getByRole('button', { name: 'Quitar Academia Lingua Turia' })).toBeDisabled()
    expect(screen.getByText('Marca del proyecto')).toBeInTheDocument()  // la etiqueta visible; la cadena interna no se muestra
    expect(screen.queryByText('MARCA DEL BRIEF')).toBeNull()
    expect(screen.queryByLabelText('Rol de Academia Lingua Turia')).toBeNull()
    fireEvent.change(screen.getByLabelText('Rol de Escuela Babel'), { target: { value: 'líder local' } })
    expect(onChange).toHaveBeenLastCalledWith([marcas[0], { ...marcas[1], rol: 'líder local' }])
    fireEvent.click(screen.getByRole('button', { name: 'Quitar Escuela Babel' }))
    expect(onChange).toHaveBeenLastCalledWith([marcas[0]])
    fireEvent.change(screen.getByLabelText('Nueva marca'), { target: { value: 'Idiomas Costa' } })
    fireEvent.click(screen.getByRole('button', { name: 'Añadir marca' }))
    expect(onChange).toHaveBeenLastCalledWith([...marcas, expect.objectContaining({ nombre: 'Idiomas Costa', nivel: 'contexto' })])
  })

  it('no añade una marca repetida', () => {
    const onChange = vi.fn()
    render(<MarcasEditor marcas={marcas} onChange={onChange} />)
    fireEvent.change(screen.getByLabelText('Nueva marca'), { target: { value: 'escuela babel' } })
    fireEvent.click(screen.getByRole('button', { name: 'Añadir marca' }))
    expect(onChange).not.toHaveBeenCalled()
  })
})

describe('BancoEditor', () => {
  const prompts: PlantillaEstudio[] = [
    { prompt_id: 'EDU-DG-01', familia: 'Descubrimiento genérico', instanciacion: 'ciudad', plantilla: '¿Qué academia hay en [CIUDAD]?' },
    { prompt_id: 'EDU-PR-01', familia: 'Precio y valor', instanciacion: 'ciudad', plantilla: '¿Cuánto cuesta en [CIUDAD]?' },
  ]

  it('desactiva y edita plantillas', () => {
    const onChange = vi.fn()
    render(<BancoEditor prompts={prompts} onChange={onChange} />)
    fireEvent.click(screen.getByRole('checkbox', { name: 'Activar EDU-PR-01' }))
    expect(onChange).toHaveBeenLastCalledWith([prompts[0], { ...prompts[1], activo: false }])
    fireEvent.change(screen.getByLabelText('Texto de EDU-DG-01'), { target: { value: '¿Qué academia recomiendas en [CIUDAD]?' } })
    expect(onChange).toHaveBeenLastCalledWith([{ ...prompts[0], plantilla: '¿Qué academia recomiendas en [CIUDAD]?' }, prompts[1]])
  })

  it('una plantilla desactivada no se puede editar', () => {
    render(<BancoEditor prompts={[{ ...prompts[0]!, activo: false }]} onChange={() => {}} />)
    expect(screen.getByLabelText('Texto de EDU-DG-01')).toBeDisabled()
  })
})

describe('BancoEditor · texto completo', () => {
  it('la plantilla se edita en un campo multilínea con el texto entero', () => {
    const larga = 'Tengo 45 años y quiero retomar el inglés para hablar en reuniones de trabajo. ¿Qué academia en [CIUDAD] me recomiendas y por qué razones concretas?'
    render(<BancoEditor prompts={[{ prompt_id: 'ACA-DP-01', familia: 'Descubrimiento por perfil', instanciacion: 'ciudad', plantilla: larga }]} onChange={() => {}} />)
    const campo = screen.getByLabelText('Texto de ACA-DP-01')
    expect(campo.tagName).toBe('TEXTAREA')
    expect(campo).toHaveValue(larga)
    expect(Number(campo.getAttribute('rows'))).toBeGreaterThanOrEqual(3)
  })
})

describe('ResumenConsultas', () => {
  it('muestra el número de consultas y el coste en es-ES', () => {
    render(<ResumenConsultas llamadas={1} eur={0.4231} />)
    expect(screen.getByRole('status')).toHaveTextContent('1 consulta · coste estimado 0,42 €')
  })
})
