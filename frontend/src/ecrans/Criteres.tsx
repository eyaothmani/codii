import { CircleAlert, CircleCheck, CircleDashed, CircleDot, CircleHelp, CircleX, FileUp, Printer } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

import { verifierCriteres } from '../api'
import { BoutonSource } from '../codii/BoutonSource'
import { Entete } from '../codii/Entete'
import { LienPreuve } from '../codii/LienPreuve'
import { Marque } from '../codii/Logo'
import { VueCode } from '../codii/VueCode'
import { fr } from '../codii/theme'
import { useContenu } from '../depots'
import { CRITERES_EXEMPLE } from '../exemples/criteres'
import type { Critere, Rapport, Source, Verdict } from '../types'

const VERDICTS: Record<Verdict, { nom: string; Icone: typeof CircleX; classe: string; barre: string }> = {
  respecte: { nom: 'Respecté', Icone: CircleCheck, classe: 'text-texte', barre: 'bg-texte' },
  partiel: { nom: 'En partie', Icone: CircleDot, classe: 'text-doux', barre: 'bg-controle' },
  non: { nom: 'Non respecté', Icone: CircleX, classe: 'text-critique', barre: 'bg-critique' },
  inverifiable: { nom: 'Impossible à vérifier', Icone: CircleHelp, classe: 'text-discret', barre: 'bg-relief' },
}
const ORDRE: Verdict[] = ['respecte', 'partiel', 'non', 'inverifiable']
const TAILLE_MAX = 5_000_000

type Props = {
  depot: Rapport
  theme: string
  criteres: Critere[]
  onCriteres: (criteres: Critere[]) => void
  onBasculer: () => void
  onAccueil: () => void
  onRapport: () => void
  onChat: () => void
}

export function Criteres({ depot, theme, criteres, onCriteres, onBasculer, onAccueil, onRapport, onChat }: Props) {
  const [encours, setEncours] = useState(false)
  const [erreur, setErreur] = useState('')
  const arret = useRef<AbortController | null>(null)
  useEffect(() => () => arret.current?.abort(), [])

  async function verifier(document: Blob) {
    if (document.size > TAILLE_MAX) return setErreur('Ce document dépasse 5 Mo.')
    const controle = new AbortController()
    arret.current = controle
    setErreur('')
    setEncours(true)
    onCriteres([])
    try {
      setErreur(await verifierCriteres(depot.id, document, onCriteres, controle.signal))
    } catch (e) {
      if (!controle.signal.aborted) setErreur((e as Error).message)
    } finally {
      if (arret.current === controle) setEncours(false)
    }
  }

  function recommencer() {
    arret.current?.abort()
    arret.current = null
    setEncours(false)
    setErreur('')
    onCriteres([])
  }

  return (
    <div data-theme={theme} className="min-h-screen bg-fond font-sans text-texte">
      <Entete theme={theme} onBasculer={onBasculer} depot={depot.nom} vue="criteres" onAccueil={onAccueil} onRapport={onRapport} onChat={onChat} actif={encours} />
      <main className="mx-auto max-w-[1280px] px-4 py-8 sm:px-6">
        {criteres.length === 0 ? (
          <Depot depot={depot} encours={encours} erreur={erreur} onVerifier={verifier} onExemple={() => onCriteres(CRITERES_EXEMPLE)} />
        ) : (
          <Resultat depot={depot} criteres={criteres} encours={encours} erreur={erreur} onRecommencer={recommencer} />
        )}
      </main>
    </div>
  )
}

type DepotProps = {
  depot: Rapport
  encours: boolean
  erreur: string
  onVerifier: (document: Blob) => void
  onExemple: () => void
}

function Depot({ depot, encours, erreur, onVerifier, onExemple }: DepotProps) {
  const [survole, setSurvole] = useState(false)
  const [texte, setTexte] = useState('')
  const choix = useRef<HTMLInputElement>(null)

  return (
    <>
      <h1 className="max-w-[18ch] text-4xl leading-[1.06] font-semibold tracking-[-0.03em] sm:text-5xl">
        Vos critères, vérifiés dans le code
      </h1>
      <p className="mt-3 max-w-[62ch] text-lg leading-snug text-doux">
        Déposez un cahier des charges, une norme d’équipe ou une grille de notation. Codii dit pour chaque point s’il est
        respecté, montre les lignes qui le prouvent et propose quoi améliorer.
      </p>

      {depot.exemple ? (
        <div className="mt-8 rounded-xl border-2 border-dashed border-controle p-8">
          <p className="text-xl font-semibold">{depot.nom} est un dépôt d’exemple</p>
          <p className="mt-1 max-w-[60ch] text-doux">
            {depot.id === 'boutique-api'
              ? 'Une vérification est déjà prête : six critères, avec leurs preuves.'
              : 'Pour vérifier votre document, analysez d’abord un vrai dépôt GitHub depuis l’accueil.'}
          </p>
          {depot.id === 'boutique-api' && (
            <button type="button" onClick={onExemple} className="mt-5 h-12 rounded-lg bg-texte px-5 font-semibold text-fond transition-[transform,opacity] duration-150 ease-out hover:opacity-90 active:scale-[0.98]">
              Voir la vérification
            </button>
          )}
        </div>
      ) : (
        <div className="mt-8 grid gap-8 lg:grid-cols-2 lg:gap-12">
          <div
            onDragOver={(e) => {
              e.preventDefault()
              setSurvole(true)
            }}
            onDragLeave={() => setSurvole(false)}
            onDrop={(e) => {
              e.preventDefault()
              setSurvole(false)
              const fichier = e.dataTransfer.files[0]
              if (fichier && !encours) onVerifier(fichier)
            }}
            className={`flex min-h-64 flex-col items-start justify-end rounded-xl border-2 border-dashed p-6 transition-colors duration-150 sm:p-8 ${
              survole ? 'border-texte bg-relief' : 'border-controle bg-surface'
            }`}
          >
            {encours ? (
              <p role="status" className="flex items-center gap-3 text-xl font-semibold">
                <span className="text-3xl"><Marque actif /></span>
                Lecture du document…
              </p>
            ) : (
              <>
                <FileUp aria-hidden className={`size-10 transition-transform duration-200 ease-out ${survole ? '-translate-y-2' : ''}`} strokeWidth={1.6} />
                <p className="mt-4 text-2xl font-semibold tracking-tight">Déposez votre PDF ici</p>
                <p className="mt-1 text-doux">PDF ou texte, 5 Mo au plus, 20 critères au plus.</p>
                <input
                  ref={choix}
                  type="file"
                  accept="application/pdf,.pdf,.txt,.md"
                  className="sr-only"
                  aria-label="Choisir un document de critères"
                  onChange={(e) => {
                    const fichier = e.target.files?.[0]
                    e.target.value = ''
                    if (fichier) onVerifier(fichier)
                  }}
                />
                <button type="button" onClick={() => choix.current?.click()} className="mt-5 h-12 rounded-lg bg-texte px-5 font-semibold text-fond transition-[transform,opacity] duration-150 ease-out hover:opacity-90 active:scale-[0.98]">
                  Choisir un fichier
                </button>
              </>
            )}
          </div>

          <form
            className="flex flex-col"
            onSubmit={(e) => {
              e.preventDefault()
              if (texte.trim().length >= 10 && !encours) onVerifier(new Blob([texte], { type: 'text/plain' }))
            }}
          >
            <label htmlFor="criteres" className="text-lg font-semibold">Ou écrivez vos critères, un par ligne</label>
            <textarea
              id="criteres"
              value={texte}
              onChange={(e) => setTexte(e.target.value)}
              maxLength={20_000}
              placeholder={'Aucun mot de passe dans le code\nLes erreurs sont journalisées\nLe projet contient des tests'}
              className="mt-2 min-h-40 flex-1 resize-y rounded-xl border-2 border-controle bg-surface p-4 text-lg leading-relaxed outline-none placeholder:text-discret focus:border-texte"
            />
            <button
              type="submit"
              disabled={texte.trim().length < 10 || encours}
              className="mt-3 h-12 self-start rounded-lg border border-controle px-5 font-medium transition-colors duration-150 enabled:hover:bg-relief disabled:text-discret"
            >
              Vérifier ces critères
            </button>
          </form>
        </div>
      )}

      {erreur && (
        <p role="alert" className="mt-5 flex gap-2 text-lg text-critique">
          <CircleAlert aria-hidden className="mt-0.5 size-5 shrink-0" />
          {erreur}
        </p>
      )}
      {!depot.exemple && (
        <p className="mt-6 text-doux">Le texte du document est envoyé au modèle de langage configuré sur ce serveur.</p>
      )}
    </>
  )
}

type ResultatProps = { depot: Rapport; criteres: Critere[]; encours: boolean; erreur: string; onRecommencer: () => void }

function Resultat({ depot, criteres, encours, erreur, onRecommencer }: ResultatProps) {
  const [rang, setRang] = useState(0)
  const nombre = (v: Verdict) => criteres.filter((c) => c.verdict === v).length
  const juges = criteres.filter((c) => c.verdict).length
  const respectes = nombre('respecte')
  const critere = criteres[Math.min(rang, criteres.length - 1)]

  return (
    <>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-4xl leading-tight font-semibold tracking-[-0.025em] tabular-nums sm:text-5xl">
            {!encours && nombre('inverifiable') === criteres.length
              ? `${criteres.length} ${criteres.length > 1 ? 'critères' : 'critère'} à vérifier vous-même`
              : `${respectes} ${respectes > 1 ? 'critères respectés' : 'critère respecté'} sur ${criteres.length}`}
          </h1>
          <p aria-live="polite" className="mt-2 text-lg text-doux">
            {encours ? `Vérification en cours, ${juges} sur ${criteres.length}` : `Vérification de ${depot.nom} terminée`}
          </p>
        </div>
        <div className="flex gap-2 print:hidden">
          <button type="button" onClick={() => window.print()} disabled={encours} className="flex h-12 items-center gap-2 rounded-lg border border-controle px-4 font-medium transition-colors duration-150 enabled:hover:bg-relief disabled:text-discret">
            <Printer aria-hidden className="size-5" />
            Enregistrer en PDF
          </button>
          <button type="button" onClick={onRecommencer} className="h-12 rounded-lg border border-controle px-4 font-medium transition-colors duration-150 hover:bg-relief">
            {encours ? 'Annuler' : 'Changer de critères'}
          </button>
        </div>
      </div>

      <div aria-hidden className="mt-7 flex h-2 gap-1">
        {ORDRE.map((v) => (
          <div key={v} className={`rounded-full transition-[flex-grow] duration-500 ease-out ${VERDICTS[v].barre}`} style={{ flexGrow: nombre(v), display: nombre(v) ? undefined : 'none' }} />
        ))}
        {juges < criteres.length && <div className="attente rounded-full bg-surface" style={{ flexGrow: criteres.length - juges }} />}
      </div>
      <ul className="mt-3 flex flex-wrap gap-x-6 gap-y-1">
        {ORDRE.filter((v) => nombre(v) > 0).map((v) => (
          <li key={v} className="flex items-center gap-2 tabular-nums">
            <Etat verdict={v} />
            {VERDICTS[v].nom} <span className="text-discret">{nombre(v)}</span>
          </li>
        ))}
      </ul>
      {erreur && <p role="alert" className="mt-4 text-lg text-critique">{erreur}</p>}

      <div className="mt-8 grid gap-10 border-t border-bord pt-6 lg:grid-cols-[400px_1fr] print:hidden">
        <ul>
          {criteres.map((c, i) => (
            <li key={i}>
              <button
                type="button"
                aria-pressed={c === critere}
                onClick={() => setRang(i)}
                className={`flex w-full gap-3 rounded-lg px-3 py-3 text-left transition-colors duration-150 ${c === critere ? 'bg-relief' : 'hover:bg-surface'}`}
              >
                <span key={c.verdict} className={c.verdict ? 'poser mt-0.5' : 'attente mt-0.5'}><Etat verdict={c.verdict} /></span>
                <span className="min-w-0">
                  <span className="block text-lg leading-snug font-medium">{fr(c.titre)}</span>
                  <span className="block text-doux">{c.verdict ? VERDICTS[c.verdict].nom : 'Vérification…'}</span>
                </span>
              </button>
              {c === critere && (
                <div className="px-1 pt-3 pb-8 lg:hidden"><Detail depot={depot} critere={c} /></div>
              )}
            </li>
          ))}
        </ul>
        <div className="hidden min-w-0 lg:block"><Detail key={rang} depot={depot} critere={critere} /></div>
      </div>

      {/* Version imprimée : tous les critères à plat. */}
      <ol className="mt-8 hidden border-t border-bord print:block">
        {criteres.map((c, i) => (
          <li key={i} className="break-inside-avoid border-b border-bord py-4">
            <p className="text-lg font-semibold">{fr(c.titre)}</p>
            <p>{c.verdict && VERDICTS[c.verdict].nom}</p>
            <p className="mt-1">{fr(c.explication ?? '')}</p>
            {c.amelioration && <p className="mt-1"><strong>À améliorer :</strong> {fr(c.amelioration)}</p>}
            {c.sources?.map((s, j) => (
              <p key={j} className="font-mono text-[12px]">{s.fichier}:{s.debut}-{s.fin} {s.note}</p>
            ))}
          </li>
        ))}
      </ol>
    </>
  )
}

function Etat({ verdict }: { verdict?: Verdict }) {
  const { Icone, classe } = verdict ? VERDICTS[verdict] : { Icone: CircleDashed, classe: 'text-discret' }
  return <Icone aria-hidden strokeWidth={2.2} className={`size-5 shrink-0 ${classe}`} />
}

function Detail({ depot, critere }: { depot: Rapport; critere: Critere }) {
  const zone = useRef<HTMLDivElement>(null)
  const [choix, setChoix] = useState({ rang: 0, tour: 0 })
  const sources = critere.sources ?? []
  const source: Source | undefined = sources[choix.rang]

  if (!critere.verdict) {
    return (
      <div role="status" className="flex items-center gap-4 py-6 text-lg text-doux">
        <span className="text-3xl"><Marque actif /></span>
        Recherche des preuves dans {depot.chemins.length} fichiers…
      </div>
    )
  }
  const { nom, classe } = VERDICTS[critere.verdict]
  return (
    <article className="entrer">
      <p className={`flex items-center gap-2 text-lg font-semibold ${classe}`}>
        <Etat verdict={critere.verdict} />
        {nom}
      </p>
      <h2 className="mt-2 max-w-[34ch] text-3xl leading-tight font-semibold tracking-[-0.02em]">{fr(critere.titre)}</h2>
      {critere.detail && <p className="mt-1 text-discret">{fr(critere.detail)}</p>}
      <p className="mt-3 max-w-[68ch] text-lg leading-normal text-doux">{fr(critere.explication ?? '')}</p>
      {critere.amelioration && (
        <>
          <h3 className="mt-6 font-semibold">Ce qu’il faut améliorer</h3>
          <p className="mt-1 max-w-[68ch] text-lg leading-normal text-doux">{fr(critere.amelioration)}</p>
        </>
      )}
      {source && (
        <div ref={zone} className="relative mt-7 grid gap-5 xl:grid-cols-[300px_1fr] xl:gap-12">
          <div>
            <h3 className="mb-2 font-semibold">{critere.verdict === 'inverifiable' ? 'Passages proches' : 'Preuves dans le code'}</h3>
            <div className="flex flex-col gap-2">
              {sources.map((s, i) => (
                <BoutonSource key={i} source={s} actif={i === choix.rang} cle={choix.tour} onClick={() => setChoix((c) => ({ rang: i, tour: c.tour + 1 }))} />
              ))}
            </div>
          </div>
          <Preuve depot={depot} source={source} cle={choix.tour} />
          <Lien zone={zone} depot={depot} source={source} cle={choix.tour} />
        </div>
      )}
    </article>
  )
}

function Preuve({ depot, source, cle }: { depot: Rapport; source: Source; cle: number }) {
  const contenu = useContenu(depot, source.fichier)
  return (
    <div data-code className="min-w-0 self-start overflow-hidden rounded-xl bg-surface">
      <p className="border-b border-bord px-4 py-2 font-mono text-[13px] break-all text-doux">{source.fichier}</p>
      {contenu.etat === 'charge' ? (
        <VueCode fichier={source.fichier} contenu={contenu.texte} surligne={source} cle={cle} delai={260} className="h-[312px]" />
      ) : (
        <p className={`h-[312px] p-4 text-doux ${contenu.etat === 'chargement' ? 'attente' : ''}`}>
          {contenu.etat === 'chargement' ? 'Ouverture du fichier…' : 'Ce fichier n’a pas pu être chargé.'}
        </p>
      )}
    </div>
  )
}

/** Le lien se mesure sur les lignes affichées : il attend que le fichier soit là. */
function Lien({ zone, depot, source, cle }: { zone: React.RefObject<HTMLDivElement | null>; depot: Rapport; source: Source; cle: number }) {
  const { etat } = useContenu(depot, source.fichier)
  return (
    <div className="hidden xl:contents">
      <LienPreuve zone={zone} cle={`${cle}-${source.fichier}-${source.debut}-${etat}`} delai={60} />
    </div>
  )
}
