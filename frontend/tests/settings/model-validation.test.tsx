import { render, screen } from '@testing-library/react'
import { ModelValidationNotice } from '@/features/settings/ModelValidationNotice'

describe('ModelValidationNotice', () => {
  it('avisa de que no se han podido validar los modelos cuando el catálogo no está disponible', () => {
    render(<ModelValidationNotice inexistentes={null} />)
    expect(screen.getByRole('status')).toHaveTextContent('No se han podido validar los modelos')
  })

  it('lista los modelos que no existen', () => {
    render(<ModelValidationNotice inexistentes={['a/uno', 'b/dos']} />)
    expect(screen.getByRole('alert')).toHaveTextContent('Estos modelos no existen')
    expect(screen.getByRole('alert')).toHaveTextContent('a/uno, b/dos')
  })

  it('en singular cuando es uno solo', () => {
    render(<ModelValidationNotice inexistentes={['a/uno']} />)
    expect(screen.getByRole('alert')).toHaveTextContent('Este modelo no existe')
  })

  it('no muestra nada si todo es válido o aún no hay dato', () => {
    const { container, rerender } = render(<ModelValidationNotice inexistentes={[]} />)
    expect(container).toBeEmptyDOMElement()
    rerender(<ModelValidationNotice inexistentes={undefined} />)
    expect(container).toBeEmptyDOMElement()
  })
})
