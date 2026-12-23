import { useCallback, useEffect, useState, type ReactNode } from 'react'

import { ErreurApi, lireDepot } from '../api'
import { Entete } from '../codii/Entete'
import { exemple } from '../depots'
import type { Alerte, Rapport } from '../types'

type Props = {
  id: string
  theme: string
  onBasculer: () => void
  onAccueil: () => void
  children: (depot: Rapport, modifier: (alerte: Alerte) => void) => ReactNode
}

/** Charge un dépôt une fois pour le rapport et le chat, avec ses états d'attente et d'erreur. */
export function AvecDepot({ id, theme, onBasculer, onAccueil, children }: Props) {
  const [depot, setDepot] = useState<Rapport | undefined>(() => exemple(id))
  const [erreur, setErreur] = useState<ErreurApi | null>(null)
  const [essai, setEssai] = useState(0)

  useEffect(() => {
    if (exemple(id)) return
    let actuel = true
    setErreur(null)
    lireDepot(id).then(
      (d) => actuel && setDepot(d),
      (e) => actuel && setErreur(e)
    )
    return () => {
      actuel = false
    }
  }, [id, essai])

  const modifier = useCallback(
    (alerte: Alerte) =>
      setDepot((d) => d && { ...d, alertes: d.alertes.map((a) => (a.id === alerte.id ? alerte : a)) }),
    []
  )

  if (depot) return <>{children(depot, modifier)}</>
  return (
    <div data-theme={theme} className="min-h-screen bg-fond font-sans text-texte">
      <Entete theme={theme} onBasculer={onBasculer} onAccueil={onAccueil} actif={!erreur} />
      {erreur ? (
        <main role="alert" className="mx-auto max-w-[1280px] px-4 py-16 sm:px-6">
          <h1 className="text-3xl font-semibold tracking-tight">
            {erreur.statut === 404 ? 'Rapport introuvable' : 'Rapport indisponible'}
          </h1>
          <p className="mt-2 max-w-[60ch] text-lg text-doux">{erreur.message}</p>
          <button
            type="button"
            onClick={erreur.statut === 404 ? onAccueil : () => setEssai((n) => n + 1)}
            className="mt-6 h-12 rounded-lg bg-texte px-5 font-semibold text-fond transition-opacity duration-150 hover:opacity-90"
          >
            {erreur.statut === 404 ? 'Analyser un dépôt' : 'Réessayer'}
          </button>
        </main>
      ) : (
        <main aria-busy="true" className="mx-auto max-w-[1280px] px-4 py-8 sm:px-6">
          <p role="status" className="text-lg text-doux">Ouverture du rapport…</p>
          <div aria-hidden className="attente mt-6 grid gap-10 lg:grid-cols-[1fr_500px]">
            <div>
              <div className="h-28 w-56 rounded-lg bg-surface" />
              <div className="mt-7 h-8 w-4/5 rounded bg-surface" />
              <div className="mt-3 h-20 rounded bg-surface" />
            </div>
            <div className="h-80 rounded-lg bg-surface" />
          </div>
          <div aria-hidden className="attente mt-10 h-96 rounded-lg bg-surface" />
        </main>
      )}
    </div>
  )
}
