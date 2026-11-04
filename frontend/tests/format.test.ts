import { formatEur, formatPct } from '@/lib/format'

describe('formato es-ES', () => {
  it('formatea porcentajes y euros', () => {
    expect(formatPct(39.4)).toBe('39,4 %')
    expect(formatEur(24300)).toBe('24.300 €')
  })
})

describe('conPlural', () => {
  it('usa el singular con 1 y el plural en el resto', async () => {
    const { conPlural } = await import('@/lib/format')
    expect(conPlural(1, 'repetición', 'repeticiones')).toBe('1 repetición')
    expect(conPlural(3, 'repetición', 'repeticiones')).toBe('3 repeticiones')
    expect(conPlural(0, 'ejecución', 'ejecuciones')).toBe('0 ejecuciones')
  })
})
