import { useState } from 'react'
import { Button, Checkbox, Input, Textarea } from '@/components'
import { conPlural, formatEur } from '@/lib/format'

export interface MarcaEstudio {
  nombre: string
  nivel: 'foco' | 'contexto'
  rol: string
  dominio: string
  alias: string[]
}

/** Marca del proyecto: no se puede quitar (el estudio siempre la incluye). */
const esMarcaDelProyecto = (m: MarcaEstudio) => /MARCA DEL BRIEF/i.test(m.rol)

/** Marcas que se van a monitorizar: se puede cambiar el rol y el nivel, añadir y quitar. */
export function MarcasEditor({ marcas, onChange }: { marcas: MarcaEstudio[]; onChange: (m: MarcaEstudio[]) => void }) {
  const [nombre, setNombre] = useState('')
  const [dominio, setDominio] = useState('')
  const cambiar = (n: string, parche: Partial<MarcaEstudio>) => onChange(marcas.map((m) => (m.nombre === n ? { ...m, ...parche } : m)))
  const anadir = () => {
    const nuevo = nombre.trim()
    if (!nuevo || marcas.some((m) => m.nombre.toLowerCase() === nuevo.toLowerCase())) return
    onChange([...marcas, { nombre: nuevo, nivel: 'contexto', rol: 'Competidor añadido a mano', dominio: dominio.trim(), alias: [] }])
    setNombre('')
    setDominio('')
  }
  return (
    <section aria-label="Marcas del estudio" className="grid gap-2">
      <table className="w-full text-left text-xs">
        <thead>
          <tr><th scope="col">Marca</th><th scope="col">Rol</th><th scope="col">Nivel</th><th scope="col">Dominio</th><th scope="col"><span className="sr-only">Quitar</span></th></tr>
        </thead>
        <tbody>
          {marcas.map((m) => (
            <tr key={m.nombre}>
              <td>{m.nombre}</td>
              <td>{esMarcaDelProyecto(m) ? <span>Marca del proyecto</span> : <Input aria-label={`Rol de ${m.nombre}`} value={m.rol} onChange={(e) => cambiar(m.nombre, { rol: e.target.value })} />}</td>
              <td>
                <select aria-label={`Nivel de ${m.nombre}`} value={m.nivel} onChange={(e) => cambiar(m.nombre, { nivel: e.target.value as MarcaEstudio['nivel'] })} className="rounded border border-[var(--border)] bg-transparent p-1">
                  <option value="foco">Foco</option>
                  <option value="contexto">Contexto</option>
                </select>
              </td>
              <td>{m.dominio || '—'}</td>
              <td><Button size="sm" disabled={esMarcaDelProyecto(m)} onClick={() => onChange(marcas.filter((x) => x.nombre !== m.nombre))} aria-label={`Quitar ${m.nombre}`}>Quitar</Button></td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="flex flex-wrap items-end gap-2">
        <label className="grid gap-1"><span>Nueva marca</span><Input aria-label="Nueva marca" value={nombre} onChange={(e) => setNombre(e.target.value)} /></label>
        <label className="grid gap-1"><span>Dominio</span><Input aria-label="Dominio de la nueva marca" value={dominio} onChange={(e) => setDominio(e.target.value)} placeholder="marca.example" /></label>
        <Button size="sm" disabled={!nombre.trim()} onClick={anadir}>Añadir marca</Button>
      </div>
    </section>
  )
}

export interface PlantillaEstudio {
  prompt_id: string
  familia: string
  intencion?: string
  prioridad?: string
  uso?: string
  instanciacion: string
  plantilla: string
  activo?: boolean
}

/** Banco de prompts: se puede ver, desactivar y editar el texto de cada plantilla. */
export function BancoEditor({ prompts, onChange }: { prompts: PlantillaEstudio[]; onChange: (p: PlantillaEstudio[]) => void }) {
  const cambiar = (id: string, parche: Partial<PlantillaEstudio>) => onChange(prompts.map((p) => (p.prompt_id === id ? { ...p, ...parche } : p)))
  return (
    <section aria-label="Banco de prompts" className="grid gap-1">
      <table className="w-full text-left text-xs">
        <thead>
          <tr><th scope="col">Activa</th><th scope="col">ID</th><th scope="col">Familia</th><th scope="col">Tipo</th><th scope="col">Plantilla</th></tr>
        </thead>
        <tbody>
          {prompts.map((p) => {
            const activa = p.activo !== false
            return (
              <tr key={p.prompt_id} data-activa={activa}>
                <td><Checkbox label={`Activar ${p.prompt_id}`} checked={activa} onCheckedChange={(c) => cambiar(p.prompt_id, { activo: c })} /></td>
                <td>{p.prompt_id}</td>
                <td>{p.familia}</td>
                <td>{p.instanciacion}</td>
                <td><Textarea aria-label={`Texto de ${p.prompt_id}`} className="w-full min-w-[22rem]" rows={Math.max(2, Math.ceil(p.plantilla.length / 55))} value={p.plantilla} disabled={!activa} onChange={(e) => cambiar(p.prompt_id, { plantilla: e.target.value })} /></td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </section>
  )
}

/** «36 consultas · coste estimado 0,42 €»: lo que se lanzará con las marcas y las plantillas activas. */
export function ResumenConsultas({ llamadas, eur }: { llamadas: number; eur: number }) {
  return <p role="status" className="text-xs font-medium">{`${conPlural(llamadas, 'consulta', 'consultas')} · coste estimado ${formatEur(eur, 2)}`}</p>
}
