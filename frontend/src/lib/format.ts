/** Formato es-ES centralizado (39,4 %, 24.300 €). D lo completa en W1. */

const nf = (min: number, max: number) => new Intl.NumberFormat('es-ES', { minimumFractionDigits: min, maximumFractionDigits: max, useGrouping: 'min2' })

export const formatNum = (v: number, decimals = 0): string => nf(decimals, decimals).format(v)
/** Score de Citación (0-100): siempre con dos decimales (27,97), igual en todas las pantallas. */
export const formatScore = (v: number): string => formatNum(v, 2)
export const formatPct = (v: number, decimals = 1): string => `${nf(decimals, decimals).format(v)} %`.replace(/ /g, ' ')
export const formatEur = (v: number, decimals = 0): string => `${nf(decimals, decimals).format(v)} €`.replace(/ /g, ' ')
export const formatDate = (iso: string): string => new Date(iso).toLocaleString('es-ES', { dateStyle: 'medium', timeStyle: 'short' })

/** «1 repetición», «2 repeticiones»: la cifra con su sustantivo en singular o plural. */
export const conPlural = (n: number, singular: string, plural: string): string => `${formatNum(n)} ${n === 1 ? singular : plural}`
