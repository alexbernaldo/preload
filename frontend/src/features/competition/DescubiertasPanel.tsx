import { useState } from 'react'
import { Link } from 'react-router-dom'
import type { components } from '@/api/schema'
import { Button, Checkbox, ErrorState, Panel } from '@/components'
import { useRecompute } from '@/features/data/checkpoints'
import { RecalcConfirm } from '@/features/data/RecalcConfirm'
import { formatNum } from '@/lib/format'
import { useAddDiscovered, useDiscovered } from './api'

type Candidata = components['schemas']['DiscoveredBrands']['candidatas'][number]

/** Marcas que los asistentes recomiendan y el estudio no monitoriza (nivel 2 del reto: descubrimiento de competidores). */
export function DescubiertasLista({ id, candidatas, aviso, onAnadir }: { id: string; candidatas: Candidata[]; aviso?: string | null; onAnadir: (nombres: string[]) => void }) {
  const [elegidas, setElegidas] = useState<string[]>([])
  const alternar = (n: string, c: boolean) => setElegidas((e) => (c ? [...e, n] : e.filter((x) => x !== n)))
  if (candidatas.length === 0) return <p>Los asistentes no han recomendado marcas nuevas en las respuestas.</p>
  return (
    <>
      {aviso && <p role="alert">{aviso}</p>}
      <table>
        <thead>
          <tr><th scope="col">Añadir</th><th scope="col">Marca</th><th scope="col">Apariciones</th><th scope="col">Asistentes</th><th scope="col">Evidencia</th></tr>
        </thead>
        <tbody>
          {candidatas.map((c) => (
            <tr key={c.nombre}>
              <td><Checkbox label={`Añadir ${c.nombre}`} checked={elegidas.includes(c.nombre)} onCheckedChange={(v) => alternar(c.nombre, v)} /></td>
              <td>{c.nombre}</td>
              <td>{formatNum(c.apariciones)}</td>
              <td>{c.motores.join(', ')}</td>
              <td><Link to={`/proyectos/${id}/datos?ids=${c.evidencia_ids.join(',')}`}>Ver respuestas</Link></td>
            </tr>
          ))}
        </tbody>
      </table>
      <p><Button variant="primary" disabled={elegidas.length === 0} onClick={() => onAnadir(elegidas)}>{`Añadir al estudio y recalcular (${formatNum(elegidas.length)})`}</Button></p>
    </>
  )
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
    <Panel title="Marcas recomendadas que no estás monitorizando">
      {q.isPending && <p role="status">Buscando marcas en las respuestas…</p>}
      {q.isError && <ErrorState error={q.error} onRetry={() => void q.refetch()} />}
      {q.data && !pendientes && <DescubiertasLista id={id} candidatas={q.data.candidatas} aviso={q.data.aviso} onAnadir={setPendientes} />}
      {pendientes && <RecalcConfirm id={id} cambio="marcas" onConfirm={(p, c) => void confirmar(p, c)} onCancel={() => setPendientes(null)} />}
      {(anadir.isError || recalcular.isError) && <ErrorState error={(anadir.error ?? recalcular.error) as Error} />}
      <p><small>Se extraen de las respuestas ya guardadas y un modelo barato deja solo marcas reales (una llamada, que se guarda). Añadirlas vuelve a detectar y juzgar todo el estudio.</small></p>
    </Panel>
  )
}
