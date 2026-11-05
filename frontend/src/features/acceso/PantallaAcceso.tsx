import { useState, type FormEvent } from 'react'
import { Button, Input, Logo, Panel } from '@/components'
import { ErrorAcceso, useEntrar, type EstadoAcceso } from './api'

/** Pantalla de acceso del modo compartido: código, aviso de privacidad y nada más. */
export function PantallaAcceso({ estado }: { estado: EstadoAcceso }) {
  const [codigo, setCodigo] = useState('')
  const entrar = useEntrar()
  const enviar = (e: FormEvent) => {
    e.preventDefault()
    if (codigo.trim()) entrar.mutate(codigo)
  }
  const error = entrar.error instanceof ErrorAcceso ? entrar.error : null
  return (
    <main className="grid min-h-screen place-items-center p-6">
      <div className="grid w-full max-w-md gap-5">
        <div className="flex items-center gap-3">
          <Logo />
          <span className="text-lg font-semibold">Preload <small className="font-normal text-[var(--fg-muted)]">visibilidad en IA</small></span>
        </div>
        <Panel title="Acceso">
          {estado.configurado === false ? (
            <p role="alert" className="text-sm">El acceso todavía no está configurado en el equipo que comparte la aplicación.</p>
          ) : (
            <form onSubmit={enviar} className="grid gap-4">
              <label className="grid gap-1.5 text-sm">
                <span className="font-medium">Código de acceso</span>
                <Input type="password" autoFocus autoComplete="off" value={codigo} onChange={(e) => setCodigo(e.target.value)} aria-describedby="acceso-privacidad" />
              </label>
              {error && <p role="alert" className="text-sm text-[var(--bad)]">{error.message}</p>}
              <Button type="submit" variant="primary" disabled={entrar.isPending || !codigo.trim()}>{entrar.isPending ? 'Comprobando…' : 'Entrar'}</Button>
            </form>
          )}
        </Panel>
        <p id="acceso-privacidad" className="text-xs text-[var(--fg-muted)]">
          {estado.aviso_privacidad ?? 'No subáis datos personales. Lo que creéis se guarda en este equipo y podéis borrarlo cuando queráis.'}
        </p>
      </div>
    </main>
  )
}
