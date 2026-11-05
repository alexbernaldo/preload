import { useEffect, type ReactNode } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { useAcceso } from './api'
import { PantallaAcceso } from './PantallaAcceso'

/** En el modo compartido, nada de la aplicación se enseña sin sesión; en local deja pasar siempre. */
export function AccesoGate({ children }: { children: ReactNode }) {
  const qc = useQueryClient()
  const { data, isPending } = useAcceso()
  useEffect(() => {
    const alCaducar = () => void qc.invalidateQueries({ queryKey: ['acceso'] }) // la API respondió 401: se vuelve a la pantalla de acceso
    window.addEventListener('preload:sin-sesion', alCaducar)
    return () => window.removeEventListener('preload:sin-sesion', alCaducar)
  }, [qc])
  if (isPending) return <p role="status" className="p-6 text-sm">Cargando…</p>
  if (data?.hosted && !data.autenticado) return <PantallaAcceso estado={data} />
  return <>{children}</>
}
