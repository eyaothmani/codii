import { useEffect, useState } from 'react'

// L'entrée du logo se joue une fois par visite, pas à chaque changement d'écran.
let entreeJouee = false

/** Les deux « i » de Codii : deux curseurs de texte posés sur un trait de surligneur. */
function DeuxI() {
  return (
    <span className="logo-ii">
      <span className="logo-encre" />
      <svg viewBox="0 0 12.5 20" className="logo-curseurs" fill="currentColor">
        <g className="logo-i">
          <path d="M0 0h3.700v3.700H0zM0 6.200h3.700V20H0z" />
        </g>
        <g className="logo-i logo-i-second">
          <path d="M8.800 0h3.700v3.700H8.800zM8.800 6.200h3.700V20H8.800z" />
        </g>
      </svg>
    </span>
  )
}

/** Mot-symbole animé. `actif` : Codii travaille, les curseurs battent. */
export function Logo({ actif = false }: { actif?: boolean }) {
  const [entree, setEntree] = useState(!entreeJouee)
  useEffect(() => {
    if (!entree) return
    const fin = window.setTimeout(() => {
      entreeJouee = true
      setEntree(false)
    }, 1900)
    return () => window.clearTimeout(fin)
  }, [entree])
  return (
    <span aria-hidden className={`logo ${entree ? 'logo-entree' : ''} ${actif ? 'logo-actif' : ''}`}>
      <span className="relative z-10">Cod</span>
      <DeuxI />
    </span>
  )
}

/** Le symbole seul, pour signaler une activité dans un texte. */
export function Marque({ actif = false }: { actif?: boolean }) {
  return (
    <span aria-hidden className={`logo ${actif ? 'logo-actif' : ''}`}>
      <DeuxI />
    </span>
  )
}
