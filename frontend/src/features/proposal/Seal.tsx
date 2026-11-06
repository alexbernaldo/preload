import { Chip, Panel } from '@/components'
import { conPlural, formatNum } from '@/lib/format'
import type { ReviewSeal } from './api'

/** Sello del revisor. Las cifras vienen del backend; no se suman ni se comparan en el cliente. */
/** Tipo de aviso del revisor tal como se lee en pantalla (el valor interno no se muestra). */
const ETIQUETAS_AVISO: Record<string, string> = {
  cifra_no_trazable: 'Cifra o afirmación sin respaldo en los datos', promesa_resultado: 'Promesa de resultado',
  comparativa_denigratoria: 'Comparativa con un competidor', tono: 'Tono', presupuesto: 'Presupuesto',
  accion_sin_hallazgo: 'Acción sin hallazgo asociado', campo_vacio: 'Información sin completar', entidad_no_catalogada: 'Marca o entidad fuera del estudio',
}
export const etiquetaAviso = (tipo: string): string => ETIQUETAS_AVISO[tipo] ?? 'Aviso del revisor'

type Incidencia = NonNullable<ReviewSeal['incidencias']>[number]

function Incidencias({ lista, etiqueta }: { lista: Incidencia[]; etiqueta: string }) {
  return (
    <ul className="grid gap-3" aria-label={etiqueta}>
      {lista.map((i) => (
        <li key={`${i.tipo}-${i.texto}`} className={`rounded border p-3 text-sm ${i.bloqueante ? 'border-red-600' : 'border-[var(--brand-neutral)]/40'}`}>
          <div className="mb-1 flex items-center gap-2"><Chip tone={i.bloqueante ? 'bad' : 'warn'}>{i.bloqueante ? 'Bloquea' : 'Aviso'}</Chip><span className="text-[var(--brand-neutral)]">{etiquetaAviso(i.tipo)}</span></div>
          <p>{i.texto}</p>
          {i.sugerencia && <p className="mt-1"><span className="text-[var(--brand-neutral)]">Sugerencia: </span>{i.sugerencia}</p>}
        </li>
      ))}
    </ul>
  )
}

export function Seal({ seal }: { seal: ReviewSeal }) {
  const incidencias = seal.incidencias ?? []
  const bloqueantes = incidencias.filter((i) => i.bloqueante)
  const menores = incidencias.filter((i) => !i.bloqueante)
  return (
    <Panel title="Sello del revisor">
      <ul className="flex flex-wrap gap-2" aria-label="Resultado de la revisión">
        <li><Chip tone={seal.cifras_no_trazables === 0 ? 'good' : 'bad'} dot>{`${formatNum(seal.cifras_verificadas)} cifras trazables · ${formatNum(seal.cifras_no_trazables)} sin traza`}</Chip></li>
        <li><Chip tone={seal.incidencias_normativas === 0 ? 'good' : 'bad'} dot>{`${formatNum(seal.incidencias_normativas)} ${seal.incidencias_normativas === 1 ? 'incidencia normativa' : 'incidencias normativas'}`}</Chip></li>
        <li><Chip tone={seal.entidades_fuera_catalogo === 0 ? 'good' : 'bad'} dot>{`${formatNum(seal.entidades_fuera_catalogo)} ${seal.entidades_fuera_catalogo === 1 ? 'entidad fuera del catálogo' : 'entidades fuera del catálogo'}`}</Chip></li>
      </ul>
      {bloqueantes.length > 0 && <div className="mt-4"><Incidencias lista={bloqueantes} etiqueta="Incidencias que bloquean" /></div>}
      {menores.length > 0 && (
        <details className="mt-4 text-sm">
          <summary className="cursor-pointer text-[var(--brand-neutral)]">{conPlural(menores.length, 'observación menor del revisor', 'observaciones menores del revisor')}</summary>
          <div className="mt-3"><Incidencias lista={menores} etiqueta="Observaciones menores" /></div>
        </details>
      )}
    </Panel>
  )
}
