import { Button, Checkbox } from '@/components'
import { conPlural } from '@/lib/format'

/** Barra de la lista de proyectos para archivar (o desarchivar) varios a la vez. */
export function BarraSeleccion({ visibles, seleccionados, verArchivados, archivando, onSeleccionarTodos, onLimpiar, onArchivar }: {
  visibles: number
  seleccionados: number
  verArchivados: boolean
  archivando?: boolean
  onSeleccionarTodos: (todos: boolean) => void
  onLimpiar: () => void
  onArchivar: () => void
}) {
  if (visibles === 0) return null
  const verbo = verArchivados ? 'Desarchivar' : 'Archivar'
  return (
    <div className="toolbar" role="group" aria-label="Selección múltiple de proyectos">
      <Checkbox ocultarEtiqueta label="Seleccionar todos los visibles" checked={seleccionados > 0 && seleccionados === visibles} onCheckedChange={onSeleccionarTodos} />
      {seleccionados > 0 && (
        <>
          <span role="status">{conPlural(seleccionados, 'proyecto seleccionado', 'proyectos seleccionados')}</span>
          <Button size="sm" variant="primary" disabled={archivando} onClick={onArchivar}>{`${verbo} ${conPlural(seleccionados, 'proyecto', 'proyectos')}`}</Button>
          <Button size="sm" variant="ghost" onClick={onLimpiar}>Quitar selección</Button>
        </>
      )}
    </div>
  )
}
