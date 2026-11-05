import { Button } from '@/components/primitives'
import { formatEur } from '@/lib/format'
import { useAcceso, useSalir } from './api'

/** Franja del modo compartido: gasto con la clave del anfitrión, aviso al llegar al límite y salida de la sesión. */
export function BarraCompartido() {
  const { data } = useAcceso()
  const salir = useSalir()
  if (!data?.hosted || !data.autenticado) return null
  const p = data.presupuesto
  return (
    <div className="toolbar" role="region" aria-label="Modo compartido" style={{ justifyContent: 'space-between', padding: '6px 16px', fontSize: '0.8125rem' }}>
      <span>
        {data.clave_propia
          ? 'Modo compartido · usas tu propia clave de OpenRouter: el gasto va a tu cuenta.'
          : p && `Modo compartido · gasto con la clave del anfitrión: ${formatEur(p.gastado_eur, 2)} de ${formatEur(p.limite_eur, 2)}.`}
        {!data.clave_propia && p?.agotado && (
          <strong role="alert"> Se ha alcanzado el límite de gasto: puedes seguir viendo los ejemplos y tus proyectos, o poner tu propia clave en Ajustes.</strong>
        )}
      </span>
      <Button size="sm" variant="ghost" disabled={salir.isPending} onClick={() => salir.mutate()}>Salir</Button>
    </div>
  )
}
