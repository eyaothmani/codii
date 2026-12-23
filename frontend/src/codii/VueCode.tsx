import React, { useLayoutEffect, useRef } from 'react'

import type { Lignes } from '../types'

type Props = {
  fichier: string
  contenu: string
  /** N'affiche que ces lignes, avec leurs vrais numéros. */
  plage?: [number, number]
  surligne?: Lignes | null
  cle?: React.Key
  delai?: number
  /** Marque chaque ligne d'un « + » au lieu de son numéro. */
  ajout?: boolean
  /** Lignes nouvelles d'un correctif appliqué : fond relevé, « + » et arrivée échelonnée. */
  nouvelles?: Lignes
  className?: string
}

export function VueCode({ fichier, contenu, plage, surligne, cle = 0, delai = 0, ajout, nouvelles, className = '' }: Props) {
  const cadre = useRef<HTMLDivElement>(null)
  const toutes = contenu.split('\n')
  const [premiere, derniere] = plage ?? [1, toutes.length]
  const lignes = toutes.slice(premiere - 1, derniere)
  const colore = /\.(py|js)$/.test(fichier)

  // Amène les lignes citées au centre de la vue, sans jamais faire défiler la page.
  useLayoutEffect(() => {
    const el = cadre.current
    if (!el) return
    const cibles = el.querySelectorAll<HTMLElement>('[data-surligne]')
    el.scrollLeft = 0
    if (!cibles.length) {
      el.scrollTop = 0
      return
    }
    const haut = cibles[0].offsetTop
    const fin = cibles[cibles.length - 1]
    const hauteur = fin.offsetTop + fin.offsetHeight - haut
    el.scrollTop = haut - Math.max(24, (el.clientHeight - hauteur) / 2)
  }, [fichier, contenu, cle, surligne?.debut, surligne?.fin])

  const pas = surligne ? Math.min(45, 600 / (surligne.fin - surligne.debut + 1)) : 0

  return (
    <div
      ref={cadre}
      tabIndex={0}
      role="region"
      aria-label={
        surligne
          ? `${fichier}, lignes ${surligne.debut} à ${surligne.fin} surlignées`
          : `Code de ${fichier}`
      }
      className={`relative overflow-auto font-mono text-[13px] leading-6 -outline-offset-2 ${className}`}
    >
      <div className="w-max min-w-full py-2">
        {lignes.map((texte, i) => {
          const n = premiere + i
          const cite = Boolean(surligne && n >= surligne.debut && n <= surligne.fin)
          const neuve = Boolean(nouvelles && n >= nouvelles.debut && n <= nouvelles.fin)
          const nu = texte.trimStart()
          const retrait = texte.length - nu.length
          return (
            <div
              key={neuve ? `${n}-${cle}` : n}
              data-surligne={cite || undefined}
              className={`flex h-6 ${neuve ? 'inserer bg-relief' : ''}`}
              style={neuve ? ({ '--delai': `${(n - nouvelles!.debut) * 45}ms` } as React.CSSProperties) : undefined}
            >
              <span
                className={`sticky left-0 z-10 w-12 shrink-0 pr-4 text-right select-none ${neuve ? 'bg-relief' : 'bg-surface'} ${
                  cite || neuve ? 'text-texte' : 'text-discret'
                }`}
              >
                {ajout || neuve ? '+' : n}
              </span>
              <span className="relative pr-6 whitespace-pre text-texte">
                {colore ? colorer(texte) : texte}
                {cite && nu && (
                  <span
                    key={cle}
                    aria-hidden
                    className="trait absolute inset-y-px overflow-hidden select-none"
                    style={
                      {
                        left: `calc(${retrait}ch - 5px)`,
                        '--delai': `${delai + (n - surligne!.debut) * pas}ms`,
                      } as React.CSSProperties
                    }
                  >
                    <span className="trait-encre block rounded-[3px_7px_4px_6px] bg-preuve px-[5px] leading-[22px] font-medium text-encre">
                      {nu}
                    </span>
                  </span>
                )}
              </span>
            </div>
          )
        })}
      </div>
    </div>
  )
}

const JETONS =
  /(#.*$|\/\/.*$)|("""[^]*?"""|f?"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|`(?:[^`\\]|\\.)*`)|\b(def|class|return|raise|import|from|with|as|for|in|if|not|is|None|else|try|except|export|function|const|let|async|await|catch|new)\b|([A-Za-z_]\w*)(?=\()/g

function colorer(texte: string) {
  const morceaux: React.ReactNode[] = []
  let curseur = 0
  for (const m of texte.matchAll(JETONS)) {
    if (m.index! > curseur) morceaux.push(texte.slice(curseur, m.index))
    const couleur = m[1]
      ? 'var(--discret)'
      : m[2]
        ? 'var(--code-chaine)'
        : m[3]
          ? 'var(--code-mot)'
          : 'var(--code-nom)'
    morceaux.push(
      <span key={m.index} style={{ color: couleur }}>
        {m[0]}
      </span>
    )
    curseur = m.index! + m[0].length
  }
  morceaux.push(texte.slice(curseur))
  return morceaux
}
