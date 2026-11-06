import { useMemo, type ReactNode } from 'react'
import type { ColumnDef } from '@tanstack/react-table'
import { Chart, Chip, DataTable, EvidenceLink, Panel, SourceNote } from '@/components'
import { describir, MUESTRA_PEQUENA } from './charts'
import type { ModelosMotor } from '@/lib/motor'
import type { PaletaGrafico } from './colors'
import { evidenciaDe, nDe, type Col, type Especificacion, type Fila } from './especificaciones'

const vacio = (v: unknown): string => (v === null || v === undefined || v === '' ? '—' : String(v))

function TablaEquivalente({ columnas, filas }: { columnas: Col[]; filas: Fila[] }) {
  const defs = useMemo<ColumnDef<Fila, unknown>[]>(
    () => columnas.map((c) => ({ header: c.header, accessorFn: (r: Fila) => (c.formato ?? vacio)(r[c.clave]) })),
    [columnas],
  )
  return <DataTable columns={defs} data={filas} />
}

export function PanelGrafico({ spec, filas, paleta, marcaProyecto, accion, modelos }: {
  spec: Especificacion
  filas: Fila[]
  paleta: PaletaGrafico
  marcaProyecto: string
  accion?: ReactNode
  /** Modelo que respondió por motor, para los tooltips de los gráficos por motor. */
  modelos?: ModelosMotor
}) {
  // Con una sola ciudad un mapa de calor no compara nada: se muestran los datos y un aviso.
  const unaCiudad = spec.tabla === 'T4' && new Set(filas.map((f) => f.ciudad)).size <= 1
  const muestraPequena = spec.tabla === 'T4' && filas.some((f) => typeof f.n === 'number' && f.n < MUESTRA_PEQUENA)
  const option = useMemo(() => (spec.construir && !unaCiudad ? spec.construir(filas as never[], paleta, modelos) : null), [spec, filas, paleta, modelos, unaCiudad])
  const ids = useMemo(() => evidenciaDe(filas, marcaProyecto), [filas, marcaProyecto])
  const tabla = <TablaEquivalente columnas={spec.columnas} filas={filas} />
  return (
    <Panel
      title={spec.titulo}
      source={<SourceNote tabla={spec.tabla} n={nDe(filas, marcaProyecto)} />}
      actions={<>{muestraPequena && <Chip tone="warn">Muestra pequeña (n &lt; {MUESTRA_PEQUENA})</Chip>}{ids.length > 0 && <EvidenceLink ids={ids} />}{accion}</>}
    >
      {option ? (
        <Chart option={option} height={spec.altura?.(filas.length) ?? 320} ariaLabel={describir(spec.titulo, spec.descripcion(filas as never[]))} tableFallback={tabla} />
      ) : (
        <>
          {unaCiudad && <p className="table-hint" role="note">El estudio solo tiene una ciudad, así que no hay comparación entre ciudades: estas son las cifras de esa ciudad{muestraPequena ? ' (muestra pequeña: léelas como orientativas)' : ''}.</p>}
          {tabla}
        </>
      )}
    </Panel>
  )
}
