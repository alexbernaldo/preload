import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

/** Estado de la sesión en el modo compartido (`/api/acceso/estado`). Fuera de ese modo, `hosted` es false. */
export interface EstadoAcceso {
  hosted: boolean
  autenticado: boolean
  configurado?: boolean
  aviso_privacidad?: string
  caduca?: string
  clave_propia?: boolean
  presupuesto?: { limite_eur: number; gastado_eur: number; restante_eur: number; agotado: boolean }
  ejemplos?: string[]
}

export class ErrorAcceso extends Error {
  readonly code: string
  readonly reintentarEnS?: number

  constructor(message: string, code: string, reintentarEnS?: number) {
    super(message)
    this.code = code
    this.reintentarEnS = reintentarEnS
  }
}

async function pedir<T>(ruta: string, init?: RequestInit): Promise<T> {
  const res = await fetch(ruta, { credentials: 'same-origin', headers: { 'content-type': 'application/json' }, ...init })
  const cuerpo = (await res.json().catch(() => ({}))) as { error?: { code?: string; message?: string; detail?: { reintentar_en_s?: number } } }
  if (!res.ok) throw new ErrorAcceso(cuerpo.error?.message ?? 'No se ha podido completar la operación.', cuerpo.error?.code ?? 'error', cuerpo.error?.detail?.reintentar_en_s)
  return cuerpo as T
}

export function useAcceso() {
  return useQuery({
    queryKey: ['acceso'],
    queryFn: () => pedir<EstadoAcceso>('/api/acceso/estado'),
    retry: false,
    staleTime: 20_000,
    refetchInterval: (q) => (q.state.data?.hosted ? 60_000 : false),
  })
}

export const useModoCompartido = (): boolean => useAcceso().data?.hosted === true

/** Proyecto de ejemplo en solo lectura para el invitado (en local nunca lo es). */
export function useSoloLectura(id?: string): boolean {
  const { data } = useAcceso()
  return Boolean(id && data?.hosted && data.ejemplos?.includes(id))
}

export function useEntrar() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (codigo: string) => pedir<{ ok: boolean }>('/api/acceso/entrar', { method: 'POST', body: JSON.stringify({ codigo }) }),
    onSuccess: () => qc.invalidateQueries(),
  })
}

export function useSalir() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => pedir<{ ok: boolean }>('/api/acceso/salir', { method: 'POST' }),
    onSuccess: () => {
      qc.clear()
      void qc.invalidateQueries({ queryKey: ['acceso'] })
    },
  })
}

export function usePonerClave() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (clave: string) => pedir<{ clave_propia: boolean }>('/api/acceso/clave', { method: 'PUT', body: JSON.stringify({ clave }) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['acceso'] }),
  })
}

export function useQuitarClave() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => pedir<{ clave_propia: boolean }>('/api/acceso/clave', { method: 'DELETE' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['acceso'] }),
  })
}
