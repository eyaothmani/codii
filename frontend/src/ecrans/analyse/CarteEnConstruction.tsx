import { IconeSeverite } from '../../codii/Severite'
import type { Alerte, Module } from '../../types'

type Props = {
  modules: Module[]
  /** Chemins des fichiers déjà lus : un module apparaît avec son premier fichier. */
  lus: string[]
  alertes: Alerte[]
  /** Part de l'indexation, de 0 à 1 : les liens apparaissent dans l'ordre. */
  indexation: number
}

/** La carte du rapport, dessinée au rythme de l'analyse. */
export function CarteEnConstruction({ modules, lus, alertes, indexation }: Props) {
  const rangees = Math.max(1, ...modules.map((m) => m.rangee))
  const position = (m: Module) => ({ x: 16 + m.colonne * 34, y: 11 + (m.rangee * 78) / rangees })
  const poses = modules.filter((m) => m.fichiers.some((f) => lus.includes(f)))
  const liens = modules.flatMap((m) => m.depend.map((id) => ({ de: m, vers: modules.find((x) => x.id === id)! })).filter((l) => l.vers))
  const traces = liens.slice(0, Math.floor(indexation * liens.length + 0.001))

  return (
    <section aria-label="Carte des modules en construction" className="flex min-h-0 flex-1 flex-col p-4 sm:p-6">
      <p className="min-h-6 text-doux tabular-nums">
        {modules.length > 0 && <>{poses.length} sur {modules.length} modules, {traces.length} sur {liens.length} liens</>}
      </p>
      <div aria-hidden className="relative mt-2 flex-1" style={{ minHeight: Math.max(230, (rangees + 1) * 58) }}>
        <svg viewBox="0 0 100 100" preserveAspectRatio="none" className="absolute inset-0 size-full">
          {traces.map(({ de, vers }) => {
            const a = position(de)
            const b = position(vers)
            return (
              <line
                key={`${de.id}-${vers.id}`}
                x1={a.x} y1={a.y} x2={b.x} y2={b.y}
                vectorEffect="non-scaling-stroke"
                strokeWidth={1.5}
                className="pousser stroke-controle"
                style={{ transformOrigin: `${a.x}px ${a.y}px` }}
              />
            )
          })}
        </svg>
        {modules.map((m) => {
          const p = position(m)
          const pose = poses.includes(m)
          const pire = alertes.find((a) => m.fichiers.includes(a.fichier))
          return (
            <div
              key={m.id}
              className="absolute h-10 w-[29%] -translate-x-1/2 -translate-y-1/2"
              style={{ left: `${p.x}%`, top: `${p.y}%` }}
            >
              {pose ? (
                <div className="poser flex size-full items-center justify-center gap-2 rounded-lg border-2 px-1.5 border-controle bg-relief text-base font-medium sm:text-lg">
                  <span className="truncate">{m.id}</span>
                  {pire && (
                    <span className="poser flex">
                      <IconeSeverite severite={pire.severite} className="size-4" />
                    </span>
                  )}
                </div>
              ) : (
                <div className="size-full rounded-lg border border-dashed border-bord" />
              )}
            </div>
          )
        })}
      </div>
    </section>
  )
}
