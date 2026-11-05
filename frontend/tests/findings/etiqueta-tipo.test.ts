import { etiquetaTipo } from '@/features/findings/HallazgoCard'

describe('etiquetaTipo', () => {
  it('«reputacion» se lee con tilde y el resto con su etiqueta', () => {
    expect(etiquetaTipo('reputacion')).toBe('Reputación')
    expect(etiquetaTipo('geografia')).toBe('Geografía')
    expect(etiquetaTipo('competencia')).toBe('Competencia')
    expect(etiquetaTipo('otro')).toBe('otro')
  })
})
