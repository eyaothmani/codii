import { ArrowRight, Check, CircleAlert } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

import { lancerAnalyse, listerDepots } from '../api'
import { Entete } from '../codii/Entete'
import { IconeSeverite } from '../codii/Severite'
import { exempleDepuisUrl, RESUMES_EXEMPLES } from '../depots'
import type { Resume } from '../types'
import { Demonstration } from './accueil/Demonstration'

type Props = {
  theme: string
  onBasculer: () => void
  onAnalyser: (analyseId: string) => void
  onOuvrir: (depotId: string) => void
}

const URL_DEPART = 'https://github.com/pallets/itsdangerous'

export function Accueil({ theme, onBasculer, onAnalyser, onOuvrir }: Props) {
  const [saisie, setSaisie] = useState(URL_DEPART)
  const [erreur, setErreur] = useState('')
  const [verification, setVerification] = useState(false)
  const [analyses, setAnalyses] = useState<Resume[]>([])
  const champ = useRef<HTMLInputElement>(null)

  // Sans serveur, les exemples restent utilisables : cette liste est simplement absente.
  useEffect(() => {
    let actuel = true
    listerDepots().then((liste) => actuel && setAnalyses(liste), () => {})
    return () => {
      actuel = false
    }
  }, [])

  async function analyser(evenement: React.FormEvent) {
    evenement.preventDefault()
    if (verification) return
    const refuser = (motif: string) => {
      setErreur(motif)
      champ.current?.focus()
    }
    const url = saisie.trim()
    if (!url) return refuser('Collez d’abord l’URL d’un dépôt, par exemple github.com/pallets/flask.')
    if (!/^(https?:\/\/)?(www\.)?github\.com\/[\w-]+\/[\w.-]+\/?$/i.test(url)) {
      return refuser('Cette adresse n’est pas celle d’un dépôt GitHub. Format attendu : github.com/proprietaire/depot.')
    }
    const exemple = exempleDepuisUrl(url)
    if (exemple) return onOuvrir(exemple.id)
    setVerification(true)
    try {
      onAnalyser((await lancerAnalyse(url)).id)
    } catch (e) {
      setVerification(false)
      refuser((e as Error).message)
    }
  }

  return (
    <div data-theme={theme} className="min-h-screen bg-fond font-sans text-texte">
      <Entete theme={theme} onBasculer={onBasculer} actif={verification} />

      <main className="mx-auto max-w-[1200px] px-4 pb-16 sm:px-8 lg:px-10">
        <div className="grid items-end gap-5 pt-8 lg:grid-cols-[1fr_380px] lg:gap-12 lg:pt-10">
          <h1 className="text-[2.375rem] leading-[1.04] font-semibold tracking-[-0.03em] text-balance sm:text-6xl">
            Posez une question au code. La réponse est surlignée.
          </h1>
          <p className="max-w-[56ch] text-lg leading-snug text-doux lg:pb-1.5">
            Codii audite l’architecture, la sécurité et la qualité d’un dépôt, propose les
            correctifs et cite les lignes exactes de tout ce qu’il affirme.
          </p>
        </div>

        <form onSubmit={analyser} noValidate className="mt-8">
          <label htmlFor="url-depot" className="block text-base font-medium">
            Collez l’URL d’un dépôt GitHub
          </label>
          <div
            className={`mt-2 flex flex-col gap-2 rounded-xl border-2 bg-surface p-2 sm:flex-row ${
              erreur ? 'border-critique' : 'border-controle focus-within:border-texte'
            }`}
          >
            <input
              ref={champ}
              id="url-depot"
              type="url"
              inputMode="url"
              autoComplete="off"
              spellCheck={false}
              value={saisie}
              placeholder="https://github.com/proprietaire/depot"
              aria-invalid={Boolean(erreur)}
              aria-describedby="aide-url"
              onChange={(e) => {
                setSaisie(e.target.value)
                if (erreur) setErreur('')
              }}
              className="h-14 min-w-0 flex-1 rounded-lg bg-transparent px-3 text-lg text-texte outline-none placeholder:text-discret sm:px-4 sm:text-2xl"
            />
            <button
              type="submit"
              aria-disabled={verification}
              className="flex h-14 shrink-0 items-center justify-center gap-2 rounded-lg bg-texte px-7 text-lg font-semibold whitespace-nowrap text-fond transition-[transform,opacity] duration-150 ease-out hover:opacity-90 active:scale-[0.98]"
            >
              {verification ? 'Lancement…' : 'Analyser le dépôt'}
            </button>
          </div>
          <div id="aide-url" aria-live="polite" className="mt-2 min-h-6 text-base">
            {erreur ? (
              <p className="flex gap-2 text-critique">
                <CircleAlert aria-hidden className="mt-0.5 size-5 shrink-0" />
                <span>{erreur}</span>
              </p>
            ) : (
              <p className="text-doux">Dépôt public uniquement. Aucun compte requis.</p>
            )}
          </div>
        </form>

        <Demonstration />

        <Liste id="exemples" titre="Trois dépôts déjà analysés" depots={RESUMES_EXEMPLES} onOuvrir={onOuvrir} />
        {analyses.length > 0 && (
          <Liste id="analyses" titre="Vos dernières analyses" depots={analyses} onOuvrir={onOuvrir} />
        )}

        <p className="mt-10 text-discret">
          boutique-api, gestion-taches et meteo-cli sont des dépôts d’exemple au code fictif.
        </p>
      </main>
    </div>
  )
}

type ListeProps = { id: string; titre: string; depots: Resume[]; onOuvrir: (id: string) => void }

function Liste({ id, titre, depots, onOuvrir }: ListeProps) {
  return (
    <section aria-labelledby={`titre-${id}`} className="mt-16 lg:mt-20">
      <h2 id={`titre-${id}`} className="text-2xl font-semibold tracking-tight">
        {titre}
      </h2>
      <ul className="mt-5 border-t border-bord">
        {depots.map((depot) => (
          <li key={depot.id} className="border-b border-bord">
            <button
              type="button"
              onClick={() => onOuvrir(depot.id)}
              className="group grid w-full grid-cols-[1fr_auto] items-center gap-x-6 gap-y-2 py-5 text-left transition-colors duration-150 hover:bg-surface sm:px-3 lg:grid-cols-[minmax(0,1fr)_90px_190px_180px]"
            >
              <span className="min-w-0">
                <span className="block text-xl font-semibold">{depot.nom}</span>
                <span className="block text-doux">{depot.description}</span>
              </span>
              <span className="self-start text-2xl font-semibold tabular-nums lg:self-center">
                {depot.note}
                <span className="text-base font-normal text-discret">/100</span>
              </span>
              <span className="flex items-center gap-2 text-doux">
                {depot.pire ? <IconeSeverite severite={depot.pire} /> : <Check aria-hidden className="size-5 shrink-0" />}
                {depot.nombre} {depot.nombre > 1 ? 'alertes' : 'alerte'}
              </span>
              <span className="flex items-center gap-2 font-medium whitespace-nowrap lg:justify-end">
                Ouvrir le rapport
                <ArrowRight
                  aria-hidden
                  className="size-5 transition-transform duration-150 ease-out group-hover:translate-x-1"
                />
              </span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  )
}
