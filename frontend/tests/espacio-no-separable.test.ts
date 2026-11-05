import { conEspacioNoSeparable } from '@/api/client'
import { etiquetaAviso } from '@/features/proposal/Seal'

describe('conEspacioNoSeparable', () => {
  it('une la cifra con % y € para que no se partan en dos líneas, y no toca el resto', () => {
    expect(conEspacioNoSeparable('{"t":"el 21,3 % y 24.300 € en 2 años"}')).toBe('{"t":"el 21,3\u00a0% y 24.300\u00a0€ en 2 años"}')
    expect(conEspacioNoSeparable('un % suelto y € solo')).toBe('un % suelto y € solo')
  })
})

describe('etiquetaAviso', () => {
  it('muestra el tipo de aviso en lenguaje normal, nunca el valor interno', () => {
    expect(etiquetaAviso('campo_vacio')).toBe('Información sin completar')
    expect(etiquetaAviso('cifra_no_trazable')).toBe('Cifra o afirmación sin respaldo en los datos')
    expect(etiquetaAviso('algo_nuevo')).toBe('Aviso del revisor')
  })
})
