export const REPETICIONES_MIN = 1
export const REPETICIONES_MAX = 5

/** Repeticiones por defecto de cada tamaño del estudio (el servidor acepta de 1 a 5). */
export const repeticionesPorTamano = (tamano: 'rapido' | 'estandar' | 'completo'): number => (tamano === 'completo' ? 3 : 2)

/** Cuántas veces se repite cada pregunta a cada asistente. Con 1 el estudio es más barato; con más se mide mejor la variabilidad. */
export function SelectorRepeticiones({ value, onChange }: { value: number; onChange: (n: number) => void }) {
  const opciones = Array.from({ length: REPETICIONES_MAX - REPETICIONES_MIN + 1 }, (_, i) => REPETICIONES_MIN + i)
  return (
    <label className="grid gap-1 text-sm">
      <span className="font-medium">Repeticiones por consulta</span>
      <select
        aria-label="Repeticiones por consulta"
        className="w-28 rounded border border-[var(--border)] bg-transparent p-1.5"
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
      >
        {opciones.map((n) => <option key={n} value={n}>{n}</option>)}
      </select>
      <span className="text-xs text-[var(--fg-muted)]">Cada repetición multiplica el coste del estudio.</span>
    </label>
  )
}
