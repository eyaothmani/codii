import React, { useRef, useState } from 'react'

import { BoutonSource } from '../../codii/BoutonSource'
import { LienPreuve } from '../../codii/LienPreuve'
import { VueCode } from '../../codii/VueCode'
import { contenuDe, EXEMPLES as DEPOTS } from '../../depots'
import type { Source } from '../../types'

/** Le produit jouable : on choisit une question, la réponse et les lignes qui la prouvent suivent. */
export function Demonstration() {
  const zone = useRef<HTMLDivElement>(null)
  const [choix, setChoix] = useState({ question: 0, rang: 0, tour: 0 })
  const exemple = EXEMPLES[choix.question]
  const source = exemple.sources[choix.rang]
  // Seul le premier passage est orchestré ; un clic répond presque immédiatement.
  const depart = choix.tour === 0 ? 1250 : 120

  return (
    <section ref={zone} aria-label="Essayez : une question, sa réponse, sa preuve" className="relative mt-10">
      <div role="group" aria-label="Choisir une question" className="flex flex-col gap-1 border-b border-bord md:flex-row md:gap-6">
        {EXEMPLES.map((e, i) => {
          const actif = i === choix.question
          return (
            <button
              key={e.question}
              type="button"
              aria-pressed={actif}
              onClick={() => setChoix((c) => ({ question: i, rang: 0, tour: c.tour + 1 }))}
              className={`relative min-h-12 py-2.5 text-left text-lg leading-snug font-medium transition-colors duration-150 ${
                actif ? 'text-texte' : 'text-discret hover:text-texte'
              }`}
            >
              {e.question}
              <span
                aria-hidden
                className={`absolute inset-x-0 -bottom-px h-0.5 origin-left bg-texte transition-transform duration-300 ease-out ${
                  actif ? 'scale-x-100' : 'scale-x-0'
                }`}
              />
            </button>
          )
        })}
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-[400px_1fr] lg:gap-16">
        <div key={choix.question} className="flex min-h-[300px] flex-col justify-center lg:min-h-0">
          <p
            className="entrer text-xl leading-snug"
            style={{ '--delai': choix.tour === 0 ? '500ms' : '0ms' } as React.CSSProperties}
          >
            {exemple.reponse}
          </p>
          <div
            className="entrer mt-5 flex flex-col gap-2"
            style={{ '--delai': choix.tour === 0 ? '800ms' : '60ms' } as React.CSSProperties}
          >
            {exemple.sources.map((s, i) => (
              <BoutonSource
                key={`${s.fichier}-${s.debut}`}
                source={s}
                actif={i === choix.rang}
                cle={choix.tour}
                delai={depart}
                onClick={() => setChoix((c) => ({ ...c, rang: i, tour: c.tour + 1 }))}
              />
            ))}
          </div>
        </div>

        <div data-code className="min-w-0 overflow-hidden rounded-xl bg-surface">
          <p className="border-b border-bord px-4 py-2 font-mono text-[13px] text-doux">{source.fichier}</p>
          <VueCode
            fichier={source.fichier}
            contenu={contenuDe(DEPOTS[0], source.fichier)}
            plage={source.plage}
            surligne={source}
            cle={choix.tour}
            delai={depart + 300}
            className="h-[328px]"
          />
        </div>
      </div>
      <LienPreuve zone={zone} cle={choix.tour} delai={depart + 100} />
    </section>
  )
}

const EXEMPLES: {
  question: string
  reponse: string
  sources: (Source & { plage: [number, number] })[]
}[] = [
  {
    question: 'Que devient une session expirée ?',
    reponse:
      'Elle est supprimée de la base au premier appel qui la présente, puis cet appel échoue. Une session vit huit heures.',
    sources: [
      { fichier: 'auth/session.py', debut: 55, fin: 57, note: 'Suppression puis refus de l’appel', plage: [47, 59] },
      { fichier: 'auth/session.py', debut: 11, fin: 11, note: 'Durée de vie d’une session', plage: [5, 17] },
    ],
  },
  {
    question: 'Qui lit le mot de passe de la base ?',
    reponse:
      'Un seul fichier : celui qui ouvre la connexion. Le mot de passe est écrit en clair dans les réglages, c’est une alerte critique.',
    sources: [
      { fichier: 'config.py', debut: 11, fin: 11, note: 'Mot de passe écrit en clair', plage: [1, 13] },
      { fichier: 'db/connexion.py', debut: 9, fin: 16, note: 'Seul endroit qui le lit', plage: [4, 16] },
    ],
  },
  {
    question: 'Le panier se met-il à jour seul ?',
    reponse:
      'Oui, toutes les cinq secondes. Rien n’arrête cette boucle quand le panier est retiré de la page.',
    sources: [
      { fichier: 'front/panier.js', debut: 11, fin: 12, note: 'Boucle de rafraîchissement', plage: [5, 17] },
      { fichier: 'front/panier.js', debut: 15, fin: 17, note: 'Fermeture sans arrêt de la boucle', plage: [5, 17] },
    ],
  },
]
