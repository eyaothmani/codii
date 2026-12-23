import { Circle, Diamond, OctagonAlert, TriangleAlert } from 'lucide-react'

import type { Severite } from '../types'

export const SEVERITES: Severite[] = ['Critique', 'Élevé', 'Moyen', 'Faible']

/** Une forme par sévérité. Seule la critique a une couleur, le corail. */
const FORMES = {
  Critique: { Icone: OctagonAlert, classe: 'text-critique' },
  Élevé: { Icone: TriangleAlert, classe: 'text-texte' },
  Moyen: { Icone: Diamond, classe: 'text-doux' },
  Faible: { Icone: Circle, classe: 'text-discret' },
}

export function IconeSeverite({ severite, className = 'size-5' }: { severite: Severite; className?: string }) {
  const { Icone, classe } = FORMES[severite]
  return <Icone aria-hidden strokeWidth={2.2} className={`shrink-0 ${classe} ${className}`} />
}

export function Severite({ severite }: { severite: Severite }) {
  return (
    <span className={`inline-flex items-center gap-1.5 font-semibold whitespace-nowrap ${FORMES[severite].classe}`}>
      <IconeSeverite severite={severite} />
      {severite}
    </span>
  )
}
