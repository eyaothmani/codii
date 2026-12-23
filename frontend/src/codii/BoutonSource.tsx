import React from 'react'

import { fr } from './theme'
import type { Source } from '../types'

export function reference({ fichier, debut, fin }: Omit<Source, 'note'>) {
  return `${fichier}:${debut}${fin > debut ? `-${fin}` : ''}`
}

type Props = {
  source: Source
  actif: boolean
  /** Change à chaque ouverture, pour rejouer le trait. */
  cle: React.Key
  delai?: number
  onClick: () => void
}

/** Une source citée. Active, elle passe sous le surligneur comme les lignes qu'elle ouvre. */
export function BoutonSource({ source, actif, cle, delai = 0, onClick }: Props) {
  const contenu = (
    <>
      <span className="block font-mono text-sm font-medium break-all">{reference(source)}</span>
      <span className="block text-base leading-snug">{fr(source.note)}</span>
    </>
  )
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={actif}
      data-source-active={actif || undefined}
      className="relative w-full overflow-hidden rounded-md border border-controle px-3 py-2 text-left text-texte transition-colors duration-150 hover:bg-relief"
    >
      {contenu}
      {actif && (
        <span
          key={cle}
          aria-hidden
          className="trait absolute -inset-px overflow-hidden"
          style={{ '--delai': `${delai}ms` } as React.CSSProperties}
        >
          <span className="trait-encre block h-full bg-preuve px-[13px] py-[9px] text-encre">
            {contenu}
          </span>
        </span>
      )}
    </button>
  )
}
