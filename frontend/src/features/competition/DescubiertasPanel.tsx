import { useState } from 'react'
import { Link } from 'react-router-dom'
import type { components } from '@/api/schema'
import { Button, Checkbox, ErrorState, Panel } from '@/components'
import { useRecompute } from '@/features/data/checkpoints'
import { RecalcConfirm } from '@/features/data/RecalcConfirm'
import { conPlural, formatNum } from '@/lib/format'
import { useEsSoloLectura } from '@/lib/soloLectura'
import { useAddDiscovered, useDiscovered } from './api'

type Candidata = components['schemas']['DiscoveredBrands']['candidatas'][number]

/** Marcas que los asistentes recomiendan y el estudio no monitoriza (nivel 2 del reto: descubrimiento de competidores). */
export function DescubiertasLista({ id, candidatas, aviso, onAnadir }: { id: string; candidatas: Candidata[]; aviso?: string | null; onAnadir: (nombres: string[]) => void }) {
  const [elegidas, setElegidas] = useState<string[]>([])
  const soloLectura = useEsSoloLectura()
  const alternar = (n: string, c: boolean) => setElegidas((e) => (c ? [...e, n] : e.filter((x) => x !== n)))
  if (candidatas.length === 0) return <p>Los asistentes no han recomendado marcas nuevas en las respuestas.</p>
  return (
    <>
      {aviso && <p role="alert">{aviso}</p>}
      <table className="tabla-descubiertas">
        <thead>
          <tr>
            <th scope="col" className="col-casilla"><span className="visually-hidden">Añadir al estudio</span></th>
            <th scope="col">Marca</th>
            <th scope="col" className="col-apariciones">Apariciones</th>
            <th scope="col" className="col-asistentes">Asistentes</th>
            <th scope="col" className="col-evidencia">Evidencia</th>
          </tr>
        </thead>
        <tbody>
          {candidatas.map((c) => (
            <tr key={c.nombre}>
              <td className="col-casilla"><Checkbox ocultarEtiqueta label={`Añadir ${c.nombre}`} checked={elegidas.includes(c.nombre)} onCheckedChange={(v) => alternar(c.nombre, v)} /></td>
              <td>{c.nombre}{c.institucion_publica && <span className="etiqueta-publica">Alternativa pública que la IA recomienda</span>}</td>
              <td>{formatNum(c.apariciones)}</td>
              <td>{c.motores.join(', ')}</td>
              <td><Link to={`/proyectos/${id}/datos?ids=${c.evidencia_ids.join(',')}`}>Ver respuestas</Link></td>
            </tr>
          ))}
        </tbody>
      </table>
      {!soloLectura && <p><Button variant="primary" disabled={elegidas.length === 0} onClick={() => onAnadir(elegidas)}>{`Añadir al estudio y recalcular (${formatNum(elegidas.length)})`}</Button></p>}
    </>
  )
}

/** Resumen corto con la lista ya filtrada por el modelo: «La IA recomienda 22 marcas que no estás monitorizando; las más citadas: …». */
export function resumenDescubiertas(candidatas: Candidata[]): string | null {
  const competidores = candidatas.filter((c) => !c.institucion_publica)
  const publicas = candidatas.length - competidores.length
  if (competidores.length === 0 && publicas === 0) return null
  const top = competidores.slice(0, 3).map((c) => `${c.nombre} (${formatNum(c.apariciones)})`).join(', ')
  const base = `La IA recomienda ${conPlural(competidores.length, 'marca', 'marcas')} que no estás monitorizando`
  const alternativas = publicas > 0 ? ` y ${conPlural(publicas, 'alternativa pública', 'alternativas públicas')}` : ''
  return `${base}${alternativas}${top ? `; las más citadas: ${top}` : ''}.`
}

export function DescubiertasPanel({ id }: { id: string }) {
  const q = useDiscovered(id)
  const anadir = useAddDiscovered(id)
  const recalcular = useRecompute(id)
  const [pendientes, setPendientes] = useState<string[] | null>(null)

  const confirmar = async (desdePaso: string, costeEur: number) => {
    if (!pendientes) return
    await anadir.mutateAsync(pendientes)
    await recalcular.mutateAsync({ desde_paso: desdePaso, confirmo_coste: costeEur > 0 })
    setPendientes(null)
    void q.refetch()
  }

  return (
    <div id="marcas-recomendadas">
    <Panel title="Marcas recomendadas que no estás monitorizando">
      {q.isPending && <p role="status">Buscando marcas en las respuestas…</p>}
      {q.isError && <ErrorState error={q.error} onRetry={() => void q.refetch()} />}
      {q.data && !pendientes && <DescubiertasLista id={id} candidatas={q.data.candidatas} aviso={q.data.aviso} onAnadir={setPendientes} />}
      {pendientes && <RecalcConfirm id={id} cambio="marcas" onConfirm={(p, c) => void confirmar(p, c)} onCancel={() => setPendientes(null)} />}
      {(anadir.isError || recalcular.isError) && <ErrorState error={(anadir.error ?? recalcular.error) as Error} />}
      <p><small>Se extraen de las respuestas ya guardadas y un modelo barato deja solo marcas reales (una llamada, que se guarda). Añadirlas vuelve a detectar y juzgar todo el estudio.</small></p>
    </Panel>
    </div>
  )
}
