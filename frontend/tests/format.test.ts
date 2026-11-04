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

describe('redondeo mitad hacia arriba (igual que el backend)', () => {
  it('17/80 = 21,25 % se muestra 21,3 % aunque el binario sea 21.249999999999996', async () => {
    const { formatPct, formatNum, redondear } = await import('@/lib/format')
    expect(formatPct(21.25)).toBe('21,3 %')
    expect(formatPct(21.249999999999996)).toBe('21,3 %')
    expect(formatPct(0.2125 * 100)).toBe('21,3 %')
    expect(formatNum(2.675, 2)).toBe('2,68')
    expect(redondear(41.25, 1)).toBe(41.3)
    expect(redondear(-1.25, 1)).toBe(-1.3)
    expect(formatNum(1234.5)).toBe('1235')
  })
})
