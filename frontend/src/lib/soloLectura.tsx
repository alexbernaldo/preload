import { createContext, useContext, type ReactNode } from 'react'

/** Verdadero dentro de un proyecto de ejemplo del modo compartido: las pantallas ocultan lo que escribe. */
const SoloLecturaContext = createContext(false)

export const SoloLecturaProvider = ({ valor, children }: { valor: boolean; children: ReactNode }) => (
  <SoloLecturaContext.Provider value={valor}>{children}</SoloLecturaContext.Provider>
)

export const useEsSoloLectura = (): boolean => useContext(SoloLecturaContext)
