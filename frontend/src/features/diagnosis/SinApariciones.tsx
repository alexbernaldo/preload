import { Link } from 'react-router-dom'
import { Panel } from '@/components'

/** Estado de un estudio en el que ninguna marca monitorizada aparece: no hay líder ni puesto que mostrar. */
export function SinApariciones({ projectId }: { projectId: string }) {
  return (
    <Panel title="Ninguna de las marcas monitorizadas aparece en las respuestas">
      <p>
        Los asistentes han respondido a las consultas, pero no han nombrado a ninguna de las marcas del estudio. Sin apariciones no hay
        puntuación, puesto ni líder que comparar.
      </p>
      <p>
        Revisa en <Link to={`/proyectos/${projectId}/competencia`}>Competencia</Link> las marcas que sí recomiendan y que todavía no
        monitorizas: puedes añadirlas al estudio y recalcular.
      </p>
    </Panel>
  )
}
