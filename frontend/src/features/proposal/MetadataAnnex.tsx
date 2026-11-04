import { Panel } from '@/components'
import { conPlural } from '@/lib/format'
import { motorConModelo } from '@/lib/motor'
import type { Proposal } from './api'

type Meta = NonNullable<Proposal['metadatos']>

/** Anexo de la propuesta: qué modelo respondió de verdad en cada parte del trabajo (según las trazas, no la configuración). */
export function MetadataAnnex({ meta }: { meta: Meta }) {
  return (
    <Panel title="Anexo · Modelos utilizados" source={<span className="text-xs text-[var(--brand-neutral)]">Modelo que respondió, según la traza de cada paso</span>}>
      {meta.motores.length > 0 && (
        <section aria-labelledby="anexo-motores" className="mb-4">
          <h3 id="anexo-motores" className="text-sm font-semibold">Asistentes consultados{meta.ejecuciones != null ? ` · ${conPlural(meta.ejecuciones, 'ejecución', 'ejecuciones')}` : ''}</h3>
          <ul className="mt-2 grid gap-1 text-sm">
            {meta.motores.map((m) => <li key={m.motor}>{motorConModelo(m.motor, m.modelos.join(', '))}{m.busqueda ? ` · ${m.busqueda}` : ''}</li>)}
          </ul>
          {meta.limitacion_busqueda && <p className="mt-2 max-w-[72ch] text-sm text-[var(--fg-muted)]">{meta.limitacion_busqueda}</p>}
        </section>
      )}
      {meta.modelos.length > 0 && (
        <section aria-labelledby="anexo-modelos">
          <h3 id="anexo-modelos" className="text-sm font-semibold">Análisis y redacción</h3>
          <table className="mt-2 text-sm">
            <tbody>
              {meta.modelos.map((m) => (
                <tr key={m.rol}><th scope="row" className="pr-4 text-left font-normal text-[var(--fg-muted)]">{m.rol}</th><td className="font-mono">{m.modelo}</td></tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </Panel>
  )
}
