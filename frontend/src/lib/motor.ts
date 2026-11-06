/** Modelos que respondieron de verdad por motor (`StudySummary.modelos_motor`): motor -> «id-a, id-b». */
export type ModelosMotor = Record<string, string>

/** «ChatGPT · openai/gpt-4o-mini»; sin modelo conocido (estudio subido por CSV) solo el nombre del motor. */
export const motorConModelo = (motor: string, modelo?: string | null): string => (modelo ? `${motor} · ${modelo}` : motor)

/** Aplana `modelos_motor` de la API a un texto por motor. */
export function modelosPorMotor(modelos: Record<string, string[]> | null | undefined): ModelosMotor {
  return Object.fromEntries(Object.entries(modelos ?? {}).filter(([, v]) => v.length > 0).map(([k, v]) => [k, v.join(', ')]))
}
