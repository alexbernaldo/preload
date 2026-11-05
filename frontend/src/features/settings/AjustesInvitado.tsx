import { useState, type FormEvent } from 'react'
import { Button, Input, PageHeader, Panel } from '@/components'
import { useSettings } from '@/api/hooks'
import { ErrorAcceso, useAcceso, usePonerClave, useQuitarClave } from '@/features/acceso/api'
import { formatEur } from '@/lib/format'

type Rol = 'juez' | 'redaccion' | 'propuesta' | 'chatgpt' | 'gemini' | 'claude' | 'perplexity'
const ROLES: [string, Rol][] = [
  ['Juez de las respuestas', 'juez'], ['Estrategia, plan y redacción', 'redaccion'], ['Propuesta de marcas y preguntas', 'propuesta'],
  ['ChatGPT', 'chatgpt'], ['Gemini', 'gemini'], ['Claude', 'claude'], ['Perplexity', 'perplexity'],
]

/** Ajustes en el modo compartido: solo lectura, salvo la clave propia de OpenRouter, que vale solo para esta sesión. */
export default function AjustesInvitado() {
  const { data: ajustes } = useSettings()
  const { data: acceso } = useAcceso()
  const poner = usePonerClave()
  const quitar = useQuitarClave()
  const [clave, setClave] = useState('')
  const error = poner.error instanceof ErrorAcceso ? poner.error.message : null
  const enviar = (e: FormEvent) => {
    e.preventDefault()
    if (clave.trim()) poner.mutate(clave, { onSuccess: () => setClave('') })
  }
  const p = acceso?.presupuesto
  return (
    <div className="mx-auto grid w-full max-w-4xl gap-6">
      <PageHeader title="Ajustes" description="En el modo compartido los ajustes son de solo lectura." />
      <Panel title="Tu clave de OpenRouter">
        <form onSubmit={enviar} className="grid gap-3">
          <p className="text-sm">
            {acceso?.clave_propia
              ? 'Estás usando tu propia clave: los estudios que lances se cobran en tu cuenta de OpenRouter y no cuentan para el límite compartido.'
              : p
                ? `Ahora los estudios usan la clave del anfitrión, con un límite compartido de ${formatEur(p.limite_eur, 2)} (llevan gastados ${formatEur(p.gastado_eur, 2)}). Si prefieres no gastar de ese límite, pon tu propia clave.`
                : 'Los estudios usan la clave del anfitrión.'}
          </p>
          <label className="grid gap-1.5 text-sm">
            <span className="font-medium">Usar mi propia clave de OpenRouter</span>
            <Input type="password" autoComplete="off" placeholder="sk-or-v1-…" value={clave} onChange={(e) => setClave(e.target.value)} className="font-mono text-sm" />
          </label>
          {error && <p role="alert" className="text-xs text-[var(--bad)]">{error}</p>}
          <div className="flex flex-wrap gap-2">
            <Button type="submit" variant="primary" disabled={poner.isPending || !clave.trim()}>Usar mi clave</Button>
            {acceso?.clave_propia && <Button type="button" disabled={quitar.isPending} onClick={() => quitar.mutate()}>Quitar mi clave</Button>}
          </div>
          <p className="text-xs text-[var(--fg-muted)]">Solo vale para esta sesión: se guarda en la memoria del servidor (nunca en disco ni en los registros) y desaparece al salir, al caducar la sesión o al reiniciar la aplicación.</p>
        </form>
      </Panel>
      <Panel title="Modelos y búsqueda (solo lectura)">
        <dl className="grid gap-2 text-sm">
          {ROLES.map(([etiqueta, campo]) => (
            <div key={campo} className="flex justify-between gap-4 border-b border-[var(--border)] py-1.5"><dt>{etiqueta}</dt><dd className="font-mono text-xs">{ajustes?.modelos?.[campo] ?? '—'}</dd></div>
          ))}
          {ajustes?.limites && <div className="flex justify-between gap-4 py-1.5"><dt>Tope de gasto por estudio</dt><dd>{formatEur(ajustes.limites.tope_gasto_eur, 2)}</dd></div>}
        </dl>
      </Panel>
    </div>
  )
}
