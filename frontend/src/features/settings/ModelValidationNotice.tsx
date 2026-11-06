/** Aviso sobre la validación de los modelos configurados contra el catálogo de OpenRouter.
 *  `null` = no se pudo consultar el catálogo; lista con elementos = modelos que no existen; vacía o sin dato = nada que avisar. */
export function ModelValidationNotice({ inexistentes }: { inexistentes: string[] | null | undefined }) {
  if (inexistentes === undefined || (inexistentes !== null && inexistentes.length === 0)) return null
  if (inexistentes === null) {
    return (
      <div role="status" className="rounded border border-[var(--warn)]/40 bg-[var(--warn)]/10 p-3 text-xs">
        <strong>No se han podido validar los modelos.</strong> No hay conexión con el catálogo de OpenRouter, así que no se sabe si los
        identificadores existen. El análisis se puede lanzar igualmente, pero fallará al llegar al paso de un modelo que no exista.
      </div>
    )
  }
  return (
    <div role="alert" className="rounded border border-[var(--bad)]/30 bg-[var(--bad)]/10 p-3 text-xs">
      <strong>{inexistentes.length === 1 ? 'Este modelo no existe' : 'Estos modelos no existen'} en OpenRouter:</strong>{' '}
      <span className="font-mono">{inexistentes.join(', ')}</span>. Cámbialos antes de lanzar el análisis.
    </div>
  )
}
