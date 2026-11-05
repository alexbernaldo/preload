import createClient from 'openapi-fetch'
import type { paths } from './schema'

/** Espacio no separable entre una cifra y «%» o «€» en todos los textos que llegan del servidor: así no se parten en dos líneas. */
export const conEspacioNoSeparable = (texto: string): string => texto.replace(/(\d) ([%€])/g, '$1\u00a0$2')

const fetchConEspacios: typeof fetch = async (input, init) => {
  const res = await globalThis.fetch(input, init)
  if (res.status === 401) window.dispatchEvent(new Event('preload:sin-sesion')) // modo compartido: la sesión ha caducado
  if (!(res.headers.get('content-type') ?? '').includes('application/json')) return res
  return new Response(conEspacioNoSeparable(await res.text()), { status: res.status, statusText: res.statusText, headers: res.headers })
}

export const api = createClient<paths>({ baseUrl: '/api', fetch: fetchConEspacios })
