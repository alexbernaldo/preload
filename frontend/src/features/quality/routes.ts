import { createElement } from 'react'
import { Navigate, useParams, type RouteObject } from 'react-router-dom'
import { useSettings } from '@/api/hooks'
import CalidadytrazasPage from './CalidadytrazasPage'

/** En modo presentación la pantalla técnica no existe: quien llegue por enlace vuelve al Resumen del proyecto. */
export function CalidadProtegida() {
  const { id = '' } = useParams()
  const { data, isPending } = useSettings()
  if (isPending) return null
  if (data?.modo_presentacion) return createElement(Navigate, { to: `/proyectos/${id}`, replace: true })
  return createElement(CalidadytrazasPage)
}

export const routes: RouteObject[] = [{ path: 'calidad', element: createElement(CalidadProtegida) }]
