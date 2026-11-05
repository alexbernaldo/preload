import { afterEach, describe, expect, it, vi } from 'vitest'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { AccesoGate } from '@/features/acceso/AccesoGate'
import { CheckpointBar } from '@/components'
import { SoloLecturaProvider } from '@/lib/soloLectura'

const json = (cuerpo: unknown, status = 200) => new Response(JSON.stringify(cuerpo), { status, headers: { 'content-type': 'application/json' } })

function falsearServidor(estado: object, entrar?: () => Response) {
  const llamadas: string[] = []
  vi.stubGlobal('fetch', vi.fn(async (ruta: string, init?: RequestInit) => {
    llamadas.push(`${init?.method ?? 'GET'} ${ruta}`)
    if (ruta === '/api/acceso/estado') return json(estado)
    if (ruta === '/api/acceso/entrar' && entrar) return entrar()
    return json({}, 404)
  }))
  return llamadas
}

const pintar = () => render(
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <AccesoGate><p>Contenido de la aplicación</p></AccesoGate>
  </QueryClientProvider>,
)

afterEach(() => vi.unstubAllGlobals())

describe('Acceso en el modo compartido', () => {
  it('en local deja pasar sin pedir código', async () => {
    falsearServidor({ hosted: false, autenticado: true })
    pintar()
    expect(await screen.findByText('Contenido de la aplicación')).toBeInTheDocument()
    expect(screen.queryByLabelText('Código de acceso')).not.toBeInTheDocument()
  })

  it('sin sesión enseña solo la pantalla de acceso con el aviso de privacidad', async () => {
    falsearServidor({ hosted: true, autenticado: false, configurado: true, aviso_privacidad: 'No subáis datos personales. Lo que creéis se guarda en este equipo y podéis borrarlo cuando queráis.' })
    pintar()
    expect(await screen.findByLabelText('Código de acceso')).toBeInTheDocument()
    expect(screen.getByText(/No subáis datos personales/)).toBeInTheDocument()
    expect(screen.queryByText('Contenido de la aplicación')).not.toBeInTheDocument()
  })

  it('muestra el error del servidor cuando el código no es correcto', async () => {
    const llamadas = falsearServidor({ hosted: true, autenticado: false, configurado: true }, () => json({ error: { code: 'codigo_incorrecto', message: 'El código no es correcto.', detail: {} } }, 401))
    pintar()
    await userEvent.type(await screen.findByLabelText('Código de acceso'), 'mal')
    await userEvent.click(screen.getByRole('button', { name: 'Entrar' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('El código no es correcto.')
    expect(llamadas).toContain('POST /api/acceso/entrar')
  })

  it('avisa si el servidor no tiene código configurado', async () => {
    falsearServidor({ hosted: true, autenticado: false, configurado: false })
    pintar()
    expect(await screen.findByRole('alert')).toHaveTextContent('todavía no está configurado')
  })
})

describe('Proyecto de ejemplo en solo lectura', () => {
  it('el punto de control no ofrece «Aprobar»', () => {
    render(<SoloLecturaProvider valor><CheckpointBar n={1} approved={false} onApprove={() => undefined} summary="Resumen" /></SoloLecturaProvider>)
    expect(screen.queryByRole('button', { name: 'Aprobar' })).not.toBeInTheDocument()
    expect(screen.getByText('Solo lectura')).toBeInTheDocument()
  })

  it('en un proyecto propio sí lo ofrece', () => {
    render(<CheckpointBar n={1} approved={false} onApprove={() => undefined} summary="Resumen" />)
    expect(screen.getByRole('button', { name: 'Aprobar' })).toBeInTheDocument()
  })
})
