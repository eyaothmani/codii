import React, { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { ArrowRight, ArrowUp, CircleAlert, Code, PanelRight, X } from 'lucide-react'

import { BoutonSource } from '../codii/BoutonSource'
import { Entete } from '../codii/Entete'
import { LienPreuve } from '../codii/LienPreuve'
import { Marque } from '../codii/Logo'
import { VueCode } from '../codii/VueCode'
import { mouvementReduit } from '../codii/mouvement'
import { repondreExemple, useContenu } from '../depots'
import { fr } from '../codii/theme'
import { poserQuestion } from '../api'
import type { Echange, Rapport, Source } from '../types'
import { Arborescence } from './chat/Arborescence'

type Props = {
  depot: Rapport
  theme: string
  /** Conversation gardée quand on passe au rapport et qu'on revient. */
  echanges: Echange[]
  onEchanges: (echanges: Echange[]) => void
  onBasculer: () => void
  onAccueil: () => void
  onRapport: () => void
  onCriteres: () => void
}

export function Chat({ depot, theme, echanges, onEchanges, onBasculer, onAccueil, onRapport, onCriteres }: Props) {
  return (
    <div data-theme={theme} className="flex h-dvh flex-col overflow-hidden bg-fond font-sans text-texte">
      <Entete theme={theme} onBasculer={onBasculer} depot={depot.nom} vue="chat" onAccueil={onAccueil} onRapport={onRapport} onCriteres={onCriteres} />
      <Conversation depot={depot} memoire={echanges} onEchanges={onEchanges} />
    </div>
  )
}

function Conversation({ depot, memoire, onEchanges }: { depot: Rapport; memoire: Echange[]; onEchanges: Props['onEchanges'] }) {
  const [echanges, setEchanges] = useState<Echange[]>(memoire)
  const dernier = echanges[echanges.length - 1]
  const [ouverture, setOuverture] = useState<{ echange: number; rang: number; tour: number } | null>(
    dernier?.sources ? { echange: dernier.id, rang: 0, tour: 1 } : null
  )
  const source = ouverture
    ? echanges.find((e) => e.id === ouverture.echange)?.sources?.[ouverture.rang]
    : undefined
  const [fichier, setFichier] = useState(source?.fichier ?? depot.alertes[0]?.fichier ?? depot.chemins[0])
  const [codeVisible, setCodeVisible] = useState(Boolean(source))
  const [arbreVisible, setArbreVisible] = useState(false)
  const [saisie, setSaisie] = useState('')
  const zone = useRef<HTMLDivElement>(null)
  const fil = useRef<HTMLDivElement>(null)
  const champ = useRef<HTMLInputElement>(null)
  const minuterie = useRef<number>()
  const occupe = dernier?.statut === 'recherche' || dernier?.statut === 'ecriture'
  // Seule une réponse qui vient d'arriver s'écrit mot à mot, pas celles retrouvées au retour.
  // `cadence` : mots espacés quand la réponse arrive d'un bloc ; 0 quand le serveur l'écrit au fil de l'eau.
  const [nouvelle, setNouvelle] = useState<{ id: number; cadence: number } | null>(null)
  const arret = useRef<AbortController | null>(null)
  const contenu = useContenu(depot, fichier)

  useEffect(
    () => () => {
      window.clearTimeout(minuterie.current)
      arret.current?.abort()
    },
    []
  )

  function garder(liste: Echange[]) {
    setEchanges(liste)
    if (liste.every((e) => e.statut !== 'recherche' && e.statut !== 'ecriture')) onEchanges(liste)
  }

  function ouvrir(echange: number, rang: number, s: Source) {
    // Un clic pendant l'écriture passe devant l'ouverture automatique.
    window.clearTimeout(minuterie.current)
    setFichier(s.fichier)
    setOuverture((o) => ({ echange, rang, tour: (o?.tour ?? 0) + 1 }))
    setCodeVisible(true)
    setArbreVisible(false)
  }

  function poser(question: string, base = echanges) {
    if (!question.trim() || occupe) return
    window.clearTimeout(minuterie.current)
    const id = (base[base.length - 1]?.id ?? 0) + 1
    garder([...base, { id, question: question.trim(), statut: 'recherche' }])
    setSaisie('')
    if (depot.exemple) {
      minuterie.current = window.setTimeout(() => conclure({ id, ...repondreExemple(depot.id, question.trim()) }, base, false), 1100)
      return
    }
    const controle = new AbortController()
    arret.current = controle
    let ecrit = false
    poserQuestion(
      depot.id,
      question.trim(),
      (reponse) => {
        if (!ecrit) setNouvelle({ id, cadence: 0 })
        ecrit = true
        setEchanges([...base, { id, question: question.trim(), statut: 'ecriture', reponse }])
      },
      controle.signal
    ).then(
      (fin) => conclure({ id, question: question.trim(), ...fin }, base, ecrit),
      (erreur: Error) => {
        if (!controle.signal.aborted) conclure({ id, question: question.trim(), statut: 'erreur', reponse: erreur.message }, base, true)
      }
    )
  }

  function conclure(echange: Echange, base: Echange[], ecrit: boolean) {
    garder([...base, echange])
    if (!ecrit) setNouvelle({ id: echange.id, cadence: RYTHME })
    const premiere = echange.sources?.[0]
    if (!premiere) return
    const attente = mouvementReduit() ? 0 : ecrit ? 250 : dureeEcriture(echange.reponse ?? '') + 350
    minuterie.current = window.setTimeout(() => ouvrir(echange.id, 0, premiere), attente)
  }

  // Garde la source active visible, sinon suit la fin de la conversation.
  useLayoutEffect(() => {
    const el = fil.current
    if (!el) return
    const active = el.querySelector<HTMLElement>('[data-source-active]')
    if (!active) {
      el.scrollTop = el.scrollHeight
      return
    }
    const a = active.getBoundingClientRect()
    const f = el.getBoundingClientRect()
    if (a.bottom > f.bottom - 16) el.scrollTop += a.bottom - f.bottom + 24
    if (a.top < f.top + 16) el.scrollTop -= f.top - a.top + 24
  }, [echanges, ouverture, codeVisible])

  const surligne = source && source.fichier === fichier && contenu.etat === 'charge' ? source : null

  return (
    <main ref={zone} className="relative flex min-h-0 flex-1 flex-col lg:grid lg:grid-cols-[minmax(340px,440px)_minmax(0,1fr)]">
      <h1 className="sr-only">Questions sur le code de {depot.nom}</h1>

      <section aria-label="Conversation" className="flex min-h-0 flex-1 flex-col">
        <div ref={fil} data-fil className="min-h-0 flex-1 overflow-y-auto px-4 py-6 sm:px-6">
          {echanges.length === 0 ? (
            <div className="flex min-h-full flex-col justify-end">
              <h2 className="text-3xl leading-tight font-semibold tracking-[-0.02em]">
                Que voulez-vous savoir sur {depot.nom}&nbsp;?
              </h2>
              <p className="mt-2 text-lg leading-snug text-doux">
                Chaque réponse cite les lignes qui la prouvent. Cliquez sur une source pour les voir surlignées.
              </p>
              <ul className="mt-6 border-b border-bord">
                {depot.suggestions.map((q) => (
                  <li key={q} className="border-t border-bord">
                    <button
                      type="button"
                      onClick={() => poser(q)}
                      className="group flex min-h-14 w-full items-center justify-between gap-4 py-3 text-left text-lg leading-snug font-medium transition-colors duration-150 hover:bg-surface sm:px-2"
                    >
                      {fr(q)}
                      <ArrowRight aria-hidden className="size-5 shrink-0 text-discret transition-transform duration-150 ease-out group-hover:translate-x-1" />
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          ) : (
            <ol className="flex flex-col gap-10" aria-live="polite">
              {echanges.map((e) => (
                <li key={e.id}>
                  <h2 className="text-2xl leading-tight font-semibold tracking-[-0.015em]">{fr(e.question)}</h2>
                  {e.statut === 'recherche' && (
                    <p className="mt-3 flex items-center gap-3 text-lg text-doux">
                      <span className="text-2xl"><Marque actif /></span>
                      Recherche dans {depot.chemins.length} fichiers…
                    </p>
                  )}
                  {e.statut === 'sans-preuve' && (
                    <p className="entrer mt-3 text-lg leading-normal text-doux">
                      Aucun passage du code ne permet de répondre. Codii préfère ne rien affirmer. Nommez un
                      fichier, une fonction ou reformulez la question.
                    </p>
                  )}
                  {e.statut === 'erreur' && (
                    <div role="alert" className="mt-3">
                      <p className="flex gap-2 text-lg leading-snug text-critique">
                        <CircleAlert aria-hidden className="mt-0.5 size-5 shrink-0" />
                        {e.reponse || 'La réponse n’est pas arrivée. Réessayez dans un instant.'}
                      </p>
                      <button
                        type="button"
                        onClick={() => poser(e.question, echanges.filter((x) => x.id !== e.id))}
                        className="mt-3 h-11 rounded-lg border border-controle px-5 font-medium transition-colors duration-150 hover:bg-relief"
                      >
                        Reposer la question
                      </button>
                    </div>
                  )}
                  {e.reponse && (e.statut === 'ok' || e.statut === 'ecriture') && (
                    <div>
                      <p className="mt-3 text-lg leading-normal text-doux">
                        {e.id === nouvelle?.id ? <Ecriture texte={fr(e.reponse)} cadence={nouvelle.cadence} /> : fr(e.reponse)}
                      </p>
                      {e.sources && (
                      <div
                        className={e.id === nouvelle?.id ? 'entrer' : ''}
                        style={{ '--delai': `${nouvelle?.cadence ? dureeEcriture(e.reponse) : 0}ms` } as React.CSSProperties}
                      >
                      <p className="mt-5 font-medium">{e.sources.length > 1 ? 'Sources' : 'Source'}</p>
                      <div className="mt-2 flex flex-col gap-2">
                        {e.sources.map((s, rang) => (
                          <BoutonSource
                            key={rang}
                            source={s}
                            actif={Boolean(surligne) && ouverture?.echange === e.id && ouverture.rang === rang}
                            cle={ouverture?.tour ?? 0}
                            onClick={() => ouvrir(e.id, rang, s)}
                          />
                        ))}
                      </div>
                      </div>
                      )}
                    </div>
                  )}
                </li>
              ))}
            </ol>
          )}
        </div>

        <form
          onSubmit={(ev) => {
            ev.preventDefault()
            poser(saisie)
            champ.current?.focus()
          }}
          className={`shrink-0 px-4 pb-4 sm:px-6 ${codeVisible ? 'max-lg:hidden' : ''}`}
        >
          <div className="flex items-center gap-2 rounded-xl border-2 border-controle bg-surface p-1.5 focus-within:border-texte">
            <label htmlFor="question" className="sr-only">Votre question sur le code</label>
            <input
              ref={champ}
              id="question"
              value={saisie}
              onChange={(ev) => setSaisie(ev.target.value)}
              autoComplete="off"
              placeholder="Posez une question sur le code"
              className="h-11 min-w-0 flex-1 bg-transparent px-3 text-lg outline-none placeholder:text-discret"
            />
            <button
              type="submit"
              aria-label="Envoyer la question"
              aria-disabled={!saisie.trim() || occupe}
              className={`flex size-11 shrink-0 items-center justify-center rounded-lg transition-colors duration-150 ${
                saisie.trim() && !occupe ? 'bg-texte text-fond' : 'bg-relief text-discret'
              }`}
            >
              <ArrowUp aria-hidden className="size-5" />
            </button>
          </div>
          <button
            type="button"
            onClick={() => setCodeVisible(true)}
            className="mt-2 flex h-11 w-full items-center justify-center gap-2 rounded-lg font-medium text-doux lg:hidden"
          >
            <Code aria-hidden className="size-5" />
            Parcourir les fichiers
          </button>
        </form>
      </section>

      <section
        data-code
        aria-label="Visionneuse de code"
        className={`min-h-0 min-w-0 flex-col bg-surface max-lg:h-[54%] max-lg:shrink-0 max-lg:border-t max-lg:border-bord lg:flex ${
          codeVisible ? 'flex' : 'hidden'
        }`}
      >
        <div className="flex h-12 shrink-0 items-center gap-2 border-b border-bord pr-2 pl-4">
          <p className="min-w-0 truncate font-mono text-sm font-medium">{fichier}</p>
          {contenu.etat === 'erreur' && <p role="alert" className="text-base text-critique">Fichier indisponible</p>}
          {surligne && (
            <p key={ouverture?.tour} className="entrer shrink-0 rounded-sm bg-preuve px-1.5 text-base font-medium whitespace-nowrap text-encre">
              {surligne.debut === surligne.fin ? `ligne ${surligne.debut}` : `lignes ${surligne.debut} à ${surligne.fin}`}
            </p>
          )}
          <button
            type="button"
            aria-expanded={arbreVisible}
            aria-label="Afficher les fichiers"
            onClick={() => setArbreVisible((v) => !v)}
            className="ml-auto flex size-11 shrink-0 items-center justify-center rounded-md text-doux hover:text-texte lg:hidden"
          >
            <PanelRight aria-hidden className="size-5" />
          </button>
          <button
            type="button"
            aria-label="Fermer le code"
            onClick={() => setCodeVisible(false)}
            className="flex size-11 shrink-0 items-center justify-center rounded-md text-doux hover:text-texte lg:hidden"
          >
            <X aria-hidden className="size-5" />
          </button>
        </div>
        <div className="flex min-h-0 flex-1">
          <VueCode
            key={`${fichier} ${contenu.etat}`}
            fichier={fichier}
            contenu={contenu.texte}
            surligne={surligne}
            cle={ouverture?.tour ?? 0}
            delai={320}
            className={`min-w-0 flex-1 ${arbreVisible ? 'max-lg:hidden' : ''}`}
          />
          <Arborescence
            chemins={depot.chemins}
            actif={fichier}
            onOuvrir={(chemin) => {
              setFichier(chemin)
              setArbreVisible(false)
            }}
            className={`overflow-y-auto border-bord max-lg:w-full lg:block lg:w-[184px] lg:shrink-0 lg:border-l ${arbreVisible ? '' : 'max-lg:hidden'}`}
          />
        </div>
      </section>

      <LienPreuve zone={zone} cle={`${ouverture?.tour}-${fichier}-${contenu.etat}-${Boolean(surligne)}`} delai={60} />
    </main>
  )
}

const RYTHME = 32

function dureeEcriture(texte: string) {
  return texte.split(' ').length * RYTHME
}

/** Le texte entier est présent dès le départ (lecteurs d'écran, hauteur stable) ; seuls les mots apparaissent. */
function Ecriture({ texte, cadence }: { texte: string; cadence: number }) {
  return (
    <>
      {texte.split(' ').map((mot, i) => (
        <span key={i} className="mot" style={{ '--delai': `${i * cadence}ms` } as React.CSSProperties}>
          {mot}{' '}
        </span>
      ))}
    </>
  )
}
