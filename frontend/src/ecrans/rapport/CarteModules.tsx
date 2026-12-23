import { useState } from 'react'

import { IconeSeverite } from '../../codii/Severite'
import type { Alerte, Module } from '../../types'

type Props = {
  modules: Module[]
  alertes: Alerte[]
  choix: string | null
  onChoix: (id: string | null) => void
  /** Module survolé : le rapport met ses alertes en évidence. */
  onSurvol?: (id: string | null) => void
}

export function CarteModules({ modules, alertes, choix, onChoix, onSurvol }: Props) {
  const [survol, changerSurvol] = useState<string | null>(null)
  const setSurvol = (id: string | null) => {
    changerSurvol(id)
    onSurvol?.(id)
  }
  const actif = modules.find((m) => m.id === (survol ?? choix))
  const rangees = Math.max(1, ...modules.map((m) => m.rangee))
  const position = (m: Module) => ({ x: 16 + m.colonne * 34, y: 9 + (m.rangee * 82) / rangees })
  const voisin = (m: Module) =>
    !actif || m === actif || actif.depend.includes(m.id) || m.depend.includes(actif.id)
  // Beaucoup de liens : estompés au repos, nets autour du module survolé.
  const dense = modules.reduce((n, m) => n + m.depend.length, 0) > 18
  const appelants = actif ? modules.filter((m) => m.depend.includes(actif.id)) : []

  return (
    <section aria-labelledby="titre-carte" className="min-w-0">
      <h2 id="titre-carte" className="text-2xl font-semibold tracking-tight">Carte des modules</h2>
      <div className="relative mt-4" style={{ height: 60 + rangees * 76 }}>
        <svg aria-hidden viewBox="0 0 100 100" preserveAspectRatio="none" className="absolute inset-0 size-full">
          {modules.flatMap((m) =>
            m.depend.map((id) => {
              const cible = modules.find((x) => x.id === id)
              if (!cible) return null
              const a = position(m)
              const b = position(cible)
              const lie = actif && (m === actif || cible === actif)
              return (
                <line
                  key={`${m.id}-${id}`}
                  x1={a.x} y1={a.y} x2={b.x} y2={b.y}
                  vectorEffect="non-scaling-stroke"
                  strokeWidth={lie ? 2.5 : 1.5}
                  className={`transition-opacity duration-150 ${lie ? 'stroke-texte' : 'stroke-controle'} ${actif ? (lie ? '' : 'opacity-15') : dense ? 'opacity-35' : ''}`}
                />
              )
            })
          )}
        </svg>
        {modules.map((m) => {
          const p = position(m)
          const siennes = alertes.filter((a) => m.fichiers.includes(a.fichier))
          const choisi = m.id === choix
          return (
            <button
              key={m.id}
              type="button"
              aria-pressed={choisi}
              aria-label={`Module ${m.id}, ${m.role}, ${siennes.length ? `${siennes.length} alertes, la plus grave : ${siennes[0].severite}` : 'aucune alerte'}`}
              onClick={() => onChoix(choisi ? null : m.id)}
              onMouseEnter={() => setSurvol(m.id)}
              onMouseLeave={() => setSurvol(null)}
              onFocus={() => setSurvol(m.id)}
              onBlur={() => setSurvol(null)}
              style={{ left: `${p.x}%`, top: `${p.y}%` }}
              className={`absolute flex h-11 w-[29%] -translate-x-1/2 -translate-y-1/2 items-center justify-center gap-2 rounded-lg border-2 px-1.5 text-base sm:text-lg font-medium transition-colors duration-150 ${
                choisi
                  ? 'border-texte bg-texte text-fond'
                  : voisin(m)
                    ? 'border-controle bg-surface hover:border-texte'
                    : 'border-bord bg-surface text-discret'
              }`}
            >
              <span className="truncate">{m.id}</span>
              {siennes.length > 0 && (
                <span className={`flex items-center rounded-full ${choisi ? 'bg-surface p-0.5' : ''}`}>
                  <IconeSeverite severite={siennes[0].severite} className="size-4" />
                </span>
              )}
            </button>
          )
        })}
      </div>
      <p className="mt-4 min-h-12 leading-snug text-doux">
        {actif ? (
          <>
            <strong className="font-semibold text-texte">{actif.role}.</strong>{' '}
            {actif.depend.length ? `Dépend de ${liste(actif.depend)}. ` : 'Ne dépend d’aucun module. '}
            {appelants.length ? `Utilisé par ${liste(appelants.map((m) => m.id))}.` : ''}
          </>
        ) : (
          'Chaque trait relie un module à ceux dont il dépend. Choisissez-en un pour voir ses liens et filtrer ses alertes.'
        )}
      </p>
    </section>
  )
}

function liste(noms: string[]) {
  return noms.length < 2 ? noms.join('') : `${noms.slice(0, -1).join(', ')} et ${noms[noms.length - 1]}`
}
