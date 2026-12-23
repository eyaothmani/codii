import { ArrowRight, Check, CircleAlert } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

import { annulerAnalyse, ErreurApi, suivreAnalyse } from '../api'
import { reference } from '../codii/BoutonSource'
import { Entete } from '../codii/Entete'
import { Severite } from '../codii/Severite'
import type { Alerte, Evenement, Module } from '../types'
import { CarteEnConstruction } from './analyse/CarteEnConstruction'

const ETAPES = [
  { nom: 'Clonage', phrase: 'Récupération du dépôt depuis GitHub', unite: 'opérations' },
  { nom: 'Scan', phrase: 'Lecture de chaque fichier à la recherche de failles et de défauts', unite: 'fichiers' },
  { nom: 'Indexation', phrase: 'Repérage du code pour pouvoir le citer dans les réponses', unite: 'fichiers' },
  { nom: 'Rapport', phrase: 'Calcul des notes et rédaction du rapport', unite: 'parties' },
]
const CADENCE_MS = 80
const SONDAGE_MS = 400
const ALERTES_VISIBLES = 7

type Progres = {
  active: number
  faits: number[]
  totaux: number[]
  journal: { cle: number; etape: string; texte: string }[]
  modules: Module[]
  lus: string[]
  alertes: Alerte[]
  fin?: string
  echec?: string
}

const DEPART: Progres = { active: 0, faits: [0, 0, 0, 0], totaux: [0, 0, 0, 0], journal: [], modules: [], lus: [], alertes: [] }

function avancer(p: Progres, evenements: Evenement[], premier: number): Progres {
  const s: Progres = { ...p, faits: [...p.faits], totaux: [...p.totaux], journal: [...p.journal] }
  evenements.forEach((e, i) => {
    if (e.type === 'etape') {
      s.active = ETAPES.findIndex((x) => x.nom === e.etape)
      s.totaux[s.active] = e.total
      for (let j = 0; j < s.active; j++) s.faits[j] = s.totaux[j]
    } else if (e.type === 'journal') {
      s.faits[s.active] = Math.min(s.totaux[s.active], s.faits[s.active] + 1)
      s.journal.push({ cle: premier + i, etape: e.etape, texte: e.texte })
      if (e.fichier) s.lus = [...s.lus, e.fichier]
    } else if (e.type === 'carte') s.modules = e.modules
    else if (e.type === 'alerte') s.alertes = [...s.alertes, e.alerte]
    else if (e.type === 'fin') s.fin = e.depot
    else if (e.type === 'echec') s.echec = e.message
    else if (e.type === 'annulee') s.echec = 'Cette analyse a été annulée.'
  })
  s.journal = s.journal.slice(-4)
  return s
}

type Props = {
  id: string
  theme: string
  onBasculer: () => void
  onAccueil: () => void
  onTermine: (depot: string) => void
}

export function Analyse({ id, theme, onBasculer, onAccueil, onTermine }: Props) {
  const [progres, setProgres] = useState(DEPART)
  const [nom, setNom] = useState('')
  const recus = useRef<Evenement[]>([])
  const terminer = useRef(onTermine)
  terminer.current = onTermine
  const { fin, echec } = progres

  // Le serveur va plus vite que l'œil : les événements sont rejoués à une cadence lisible,
  // de plus en plus vite quand le retard grandit.
  useEffect(() => {
    recus.current = []
    setProgres(DEPART)
    const arret = new AbortController()
    let minuterie = 0
    let depuis = 0
    let traites = 0
    let echecs = 0

    const sonder = async () => {
      try {
        const lot = await suivreAnalyse(id, depuis, arret.signal)
        echecs = 0
        depuis = lot.suivant
        setNom(lot.nom)
        recus.current.push(...lot.evenements)
        if (lot.evenements.some((e) => e.type === 'fin' || e.type === 'echec' || e.type === 'annulee')) return
      } catch (erreur) {
        if (arret.signal.aborted) return
        // Une coupure brève ne doit pas faire croire que l'analyse est perdue.
        if ((erreur as ErreurApi).statut === 404 || ++echecs > 5) {
          recus.current.push({ type: 'echec', message: (erreur as Error).message })
          return
        }
      }
      if (!arret.signal.aborted) minuterie = window.setTimeout(sonder, SONDAGE_MS)
    }
    void sonder()

    const horloge = window.setInterval(() => {
      const retard = recus.current.length - traites
      if (retard <= 0) return
      const lot = recus.current.slice(traites, traites + Math.max(1, Math.ceil(retard / 20)))
      const premier = traites
      traites += lot.length
      setProgres((p) => avancer(p, lot, premier))
    }, CADENCE_MS)
    return () => {
      arret.abort()
      window.clearTimeout(minuterie)
      window.clearInterval(horloge)
    }
  }, [id])

  // Laisse le temps de lire « Rapport prêt » avant de changer d'écran.
  useEffect(() => {
    if (!fin) return
    const passage = window.setTimeout(() => terminer.current(fin), 1100)
    return () => window.clearTimeout(passage)
  }, [fin])

  function annuler() {
    annulerAnalyse(id).catch(() => {})
    onAccueil()
  }

  const { active, faits, totaux, journal, alertes } = progres
  const part = (i: number) => (fin ? 1 : totaux[i] ? faits[i] / totaux[i] : 0)

  return (
    <div data-theme={theme} className="flex min-h-screen flex-col bg-fond font-sans text-texte">
      <Entete theme={theme} onBasculer={onBasculer} onAccueil={onAccueil} actif={!fin && !echec} />
      <main className="mx-auto flex w-full max-w-[1200px] flex-1 flex-col px-4 py-8 sm:px-8 lg:px-10 lg:py-10">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <h1 className="text-4xl leading-tight font-semibold tracking-[-0.025em] break-words sm:text-5xl">
              {fin ? 'Rapport prêt' : echec ? 'Analyse interrompue' : `Analyse de ${nom || 'votre dépôt'}`}
            </h1>
            <p aria-live="polite" className="mt-2 text-lg text-doux">
              {fin
                ? `${totaux[1]} fichiers lus, ${alertes.length} ${alertes.length > 1 ? 'alertes trouvées' : 'alerte trouvée'}`
                : echec
                  ? `Arrêt pendant l’étape ${ETAPES[active].nom}`
                  : ETAPES[active].phrase}
            </p>
          </div>
          {fin ? (
            <button type="button" onClick={() => onTermine(fin)} className="flex h-12 items-center gap-2 rounded-lg bg-texte px-5 text-base font-semibold whitespace-nowrap text-fond transition-[transform,opacity] duration-150 ease-out hover:opacity-90 active:scale-[0.98]">
              Ouvrir le rapport
              <ArrowRight aria-hidden className="size-5" />
            </button>
          ) : (
            <button type="button" onClick={echec ? onAccueil : annuler} className="h-12 rounded-lg border border-controle px-5 text-base font-medium whitespace-nowrap transition-colors duration-150 hover:bg-relief">
              {echec ? 'Changer de dépôt' : 'Annuler l’analyse'}
            </button>
          )}
        </div>

        {echec && (
          <div role="alert" className="mt-6 flex items-center gap-4 rounded-lg border border-critique p-4">
            <CircleAlert aria-hidden className="size-6 shrink-0 text-critique" />
            <p className="min-w-0 text-lg">{echec}</p>
          </div>
        )}

        <ol className="mt-8 grid grid-cols-2 gap-x-3 gap-y-5 sm:grid-cols-4">
          {ETAPES.map((e, i) => (
            <li key={e.nom} aria-current={i === active && !fin ? 'step' : undefined}>
              <div className="h-1.5 overflow-hidden rounded-full bg-relief">
                <div className="h-full origin-left rounded-full bg-texte transition-transform duration-150 ease-linear" style={{ transform: `scaleX(${part(i)})` }} />
              </div>
              <p className={`mt-2.5 flex items-center gap-1.5 text-lg font-semibold ${i <= active ? 'text-texte' : 'text-discret'}`}>
                {e.nom}
                {part(i) === 1 && <Check aria-label="terminé" className="size-5" />}
              </p>
              <p className="min-h-6 text-discret tabular-nums">
                {totaux[i] > 0 && `${fin ? totaux[i] : faits[i]} sur ${totaux[i]} ${e.unite}`}
              </p>
            </li>
          ))}
        </ol>

        <div className="mt-8 grid flex-1 gap-8 lg:grid-cols-[1fr_400px] lg:items-start lg:gap-12">
          <div className="flex min-w-0 flex-col overflow-hidden rounded-xl bg-surface lg:min-h-[480px]">
            <CarteEnConstruction modules={progres.modules} lus={progres.lus} alertes={alertes} indexation={part(2)} />
            <section aria-label="Journal de l’analyse" className="flex h-[132px] shrink-0 flex-col justify-end overflow-hidden border-t border-bord px-4 py-2.5 sm:px-6">
              <ul className="font-mono text-[13px] leading-7">
                {journal.map((ligne, i) => (
                  <li key={ligne.cle} className={`entrer flex gap-4 ${i === journal.length - 1 ? 'text-texte' : 'text-discret'}`}>
                    <span className="hidden w-24 shrink-0 sm:block">{ligne.etape}</span>
                    <span className="truncate">{ligne.texte}</span>
                  </li>
                ))}
              </ul>
            </section>
          </div>

          <section aria-labelledby="titre-alertes">
            <h2 id="titre-alertes" className="text-2xl font-semibold tracking-tight tabular-nums">
              {alertes.length === 0 ? 'Alertes' : `${alertes.length} ${alertes.length > 1 ? 'alertes' : 'alerte'}`}
            </h2>
            {alertes.length === 0 && (
              <p className="mt-3 text-doux">
                {fin ? 'Aucun problème trouvé.' : 'Rien pour l’instant. Les alertes s’affichent dès qu’un fichier est lu.'}
              </p>
            )}
            <ul className="mt-3">
              {alertes.slice(-ALERTES_VISIBLES).reverse().map((a) => (
                <li key={a.id} className="entrer border-t border-bord py-3">
                  <div className="flex items-baseline justify-between gap-3">
                    <p className="min-w-0 text-lg leading-snug font-medium">{a.titre}</p>
                    <Severite severite={a.severite} />
                  </div>
                  <p className="font-mono text-[13px] break-all text-discret">{reference(a)}</p>
                </li>
              ))}
            </ul>
            {alertes.length > ALERTES_VISIBLES && (
              <p className="border-t border-bord pt-3 text-doux tabular-nums">
                et {alertes.length - ALERTES_VISIBLES} autres, toutes dans le rapport
              </p>
            )}
          </section>
        </div>
      </main>
    </div>
  )
}
