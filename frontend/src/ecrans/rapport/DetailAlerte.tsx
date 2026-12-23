import { useState } from 'react'
import { Check, Copy } from 'lucide-react'

import { demanderCorrectif } from '../../api'
import { reference } from '../../codii/BoutonSource'
import { Marque } from '../../codii/Logo'
import { Severite } from '../../codii/Severite'
import { VueCode } from '../../codii/VueCode'
import { useContenu } from '../../depots'
import { fr } from '../../codii/theme'
import type { Alerte, Rapport } from '../../types'

type Props = {
  depot: Rapport
  alerte: Alerte
  onInterroger: () => void
  onModifier: (alerte: Alerte) => void
}

export function DetailAlerte({ depot, alerte, onInterroger, onModifier }: Props) {
  const [copie, setCopie] = useState<'non' | 'oui' | 'echec'>('non')
  const [demande, setDemande] = useState<{ etat: 'non' | 'cours' | 'refus'; message: string }>({ etat: 'non', message: '' })
  const contenu = useContenu(depot, alerte.fichier)
  const correctif = alerte.correctif ?? null
  const lignes = contenu.texte.split('\n')
  const total = lignes.length
  const [vue, setVue] = useState<'avant' | 'apres'>('avant')
  const [tour, setTour] = useState(0)
  const ajoutees = correctif === null ? [] : correctif.split('\n')
  const corrige = [...lignes.slice(0, alerte.debut - 1), ...ajoutees, ...lignes.slice(alerte.fin)].join('\n')
  const finCorrige = alerte.debut + ajoutees.length - 1
  const totalCorrige = total - (alerte.fin - alerte.debut + 1) + ajoutees.length

  function montrer(v: 'avant' | 'apres') {
    setVue(v)
    setTour((n) => n + 1)
  }

  async function proposer() {
    if (demande.etat === 'cours') return
    setDemande({ etat: 'cours', message: '' })
    try {
      const recu = await demanderCorrectif(depot.id, alerte)
      if ('impossible' in recu) return setDemande({ etat: 'refus', message: recu.impossible })
      onModifier({ ...alerte, ...recu })
      setDemande({ etat: 'non', message: '' })
      montrer('apres')
    } catch (erreur) {
      setDemande({ etat: 'refus', message: (erreur as Error).message })
    }
  }

  async function copier() {
    setCopie((await versPressePapier(correctif ?? '')) ? 'oui' : 'echec')
    window.setTimeout(() => setCopie('non'), 2200)
  }

  return (
    <article>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-doux">
        <Severite severite={alerte.severite} />
        <span>{alerte.categorie}</span>
        <span className="font-mono text-sm">{reference(alerte)}</span>
      </div>
      <h3 className="mt-2 text-3xl leading-tight font-semibold tracking-[-0.02em]">{alerte.titre}</h3>
      <p className="mt-3 max-w-[68ch] text-lg leading-normal text-doux">{fr(alerte.risque)}</p>

      {/* Le problème est au-dessus ; ici, comment il a été trouvé et comment en sortir. */}
      <dl className="mt-6 grid gap-x-10 gap-y-5 xl:grid-cols-2">
        <div>
          <dt className="font-semibold">Comment Codii l’a trouvé</dt>
          <dd className="mt-1 max-w-[60ch] leading-snug text-doux">{fr(alerte.detection ?? '')}</dd>
        </div>
        <div>
          <dt className="font-semibold">Comment le corriger</dt>
          <dd className="mt-1 max-w-[60ch] leading-snug text-doux">{fr(alerte.solution ?? '')}</dd>
        </div>
      </dl>

      {correctif !== null ? (
        <div role="group" aria-label="Version du code" className="relative mt-6 grid w-72 grid-cols-2 rounded-lg bg-surface p-1">
          <span
            aria-hidden
            className={`absolute inset-y-1 left-1 w-[calc(50%-4px)] rounded-md bg-relief transition-transform duration-250 ease-out ${
              vue === 'apres' ? 'translate-x-full' : ''
            }`}
          />
          {(['avant', 'apres'] as const).map((v) => (
            <button
              key={v}
              type="button"
              aria-pressed={vue === v}
              onClick={() => montrer(v)}
              className={`relative h-11 rounded-md font-medium transition-colors duration-150 ${vue === v ? 'text-texte' : 'text-doux hover:text-texte'}`}
            >
              {v === 'avant' ? 'Code actuel' : 'Code corrigé'}
            </button>
          ))}
        </div>
      ) : (
        <h4 className="mt-6 text-lg font-semibold">Code actuel</h4>
      )}
      {/* Les deux versions partagent la même case : la hauteur ne bouge pas quand on bascule. */}
      <div className="mt-2 grid min-h-16 overflow-hidden rounded-lg bg-surface">
        {contenu.etat !== 'charge' ? (
          <p className={`p-4 text-doux ${contenu.etat === 'chargement' ? 'attente' : ''}`}>
            {contenu.etat === 'chargement' ? 'Ouverture du fichier…' : 'Ce fichier n’a pas pu être chargé.'}
          </p>
        ) : (
        <>
        <div className={`col-start-1 row-start-1 min-w-0 transition-opacity duration-200 ${vue === 'avant' ? '' : 'invisible opacity-0'}`}>
          <VueCode
            fichier={alerte.fichier}
            contenu={contenu.texte}
            plage={[Math.max(1, alerte.debut - 2), Math.min(total, alerte.fin + 2)]}
            surligne={alerte}
            cle={tour}
          />
        </div>
        <div className={`col-start-1 row-start-1 min-w-0 transition-opacity duration-200 ${vue === 'apres' ? '' : 'invisible opacity-0'}`}>
          <VueCode
            fichier={alerte.fichier}
            contenu={corrige}
            plage={[Math.max(1, alerte.debut - 2), Math.min(totalCorrige, finCorrige + 2)]}
            nouvelles={{ debut: alerte.debut, fin: finCorrige }}
            cle={tour}
          />
        </div>
        </>
        )}
      </div>

      <div className="mt-5 flex flex-wrap items-center gap-3">
        {correctif !== null ? (
        <button
          type="button"
          onClick={copier}
          className="flex h-12 min-w-[196px] items-center justify-center gap-2 rounded-lg bg-texte px-5 font-semibold whitespace-nowrap text-fond transition-[transform,opacity] duration-150 ease-out hover:opacity-90 active:scale-[0.98]"
        >
          {copie === 'oui' ? <Check aria-hidden className="size-5" /> : <Copy aria-hidden className="size-5" />}
          {copie === 'oui' ? 'Correctif copié' : 'Copier le correctif'}
        </button>
        ) : (
          !depot.exemple && (
            <button
              type="button"
              onClick={proposer}
              aria-disabled={demande.etat === 'cours'}
              className="flex h-12 items-center justify-center gap-3 rounded-lg bg-texte px-5 font-semibold whitespace-nowrap text-fond transition-[transform,opacity] duration-150 ease-out hover:opacity-90 active:scale-[0.98]"
            >
              {demande.etat === 'cours' && <Marque actif />}
              {demande.etat === 'cours' ? 'Rédaction du correctif…' : 'Proposer un correctif'}
            </button>
          )
        )}
        <button
          type="button"
          onClick={onInterroger}
          className="h-12 rounded-lg border border-controle px-5 font-medium whitespace-nowrap transition-colors duration-150 hover:bg-relief"
        >
          Voir dans le code
        </button>
        {demande.etat === 'refus' && (
          <p role="alert" className="w-full max-w-[68ch] text-doux">{demande.message}</p>
        )}
        <p aria-live="polite" className={copie === 'echec' ? 'text-critique' : 'sr-only'}>
          {copie === 'echec'
            ? 'Copie refusée par le navigateur. Sélectionnez le code ci-dessus.'
            : copie === 'oui'
              ? 'Correctif copié'
              : ''}
        </p>
      </div>
    </article>
  )
}

async function versPressePapier(texte: string) {
  try {
    await navigator.clipboard.writeText(texte)
    return true
  } catch {
    // L'API est refusée dans certains cadres : on passe par une sélection.
    const zone = document.createElement('textarea')
    zone.value = texte
    zone.style.position = 'fixed'
    zone.style.opacity = '0'
    const focus = document.activeElement as HTMLElement | null
    document.body.append(zone)
    zone.select()
    const ok = document.execCommand('copy')
    zone.remove()
    focus?.focus()
    return ok
  }
}
