import { fireEvent, render, screen } from '@testing-library/react'
import { SelectorRepeticiones, repeticionesPorTamano } from '@/features/wizard/SelectorRepeticiones'

describe('SelectorRepeticiones', () => {
  it('ofrece de 1 a 5 repeticiones, muestra la elegida y avisa al cambiar', () => {
    const onChange = vi.fn()
    render(<SelectorRepeticiones value={2} onChange={onChange} />)
    const sel = screen.getByRole('combobox', { name: 'Repeticiones por consulta' }) as HTMLSelectElement
    expect(Array.from(sel.options).map((o) => o.value)).toEqual(['1', '2', '3', '4', '5'])
    expect(sel.value).toBe('2')
    fireEvent.change(sel, { target: { value: '1' } })
    expect(onChange).toHaveBeenCalledWith(1)
  })

  it('cada tamaño trae sus repeticiones por defecto', () => {
    expect([repeticionesPorTamano('rapido'), repeticionesPorTamano('estandar'), repeticionesPorTamano('completo')]).toEqual([2, 2, 3])
  })
})
