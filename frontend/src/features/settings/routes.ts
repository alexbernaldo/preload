import { createElement } from 'react'
import type { RouteObject } from 'react-router-dom'
import { useModoCompartido } from '@/features/acceso/api'
import AjustesPage from './AjustesPage'
import AjustesInvitado from './AjustesInvitado'

/** En el modo compartido los ajustes son los del invitado (solo lectura y clave propia); en local, los de siempre. */
function AjustesRuta() {
  return useModoCompartido() ? createElement(AjustesInvitado) : createElement(AjustesPage)
}

export const routes: RouteObject[] = [{ path: 'ajustes', element: createElement(AjustesRuta) }]
