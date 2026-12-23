import { useEffect, useState } from 'react'
import { flushSync } from 'react-dom'

export function mouvementReduit() {
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches
}

/** Fait monter un nombre jusqu'à sa valeur. JavaScript est nécessaire : le texte lui-même change. */
export function useCompteur(cible: number, duree = 900) {
  const [valeur, setValeur] = useState(() => (mouvementReduit() ? cible : 0))
  useEffect(() => {
    if (mouvementReduit()) {
      setValeur(cible)
      return
    }
    const debut = performance.now()
    let image = 0
    const avancer = (maintenant: number) => {
      const part = Math.min(1, Math.max(0, (maintenant - debut) / duree))
      setValeur(Math.round(cible * (1 - Math.pow(1 - part, 3))))
      if (part < 1) image = requestAnimationFrame(avancer)
    }
    image = requestAnimationFrame(avancer)
    return () => cancelAnimationFrame(image)
  }, [cible, duree])
  return valeur
}

type Transition = { ready: Promise<void>; finished: Promise<void>; updateCallbackDone: Promise<void> }

/** Change d'écran en fondu glissé quand le navigateur le permet, sinon immédiatement. */
export function transition(changer: () => void) {
  const page = document as unknown as { startViewTransition?: (f: () => void) => Transition }
  if (!page.startViewTransition || mouvementReduit()) return changer()
  const t = page.startViewTransition(() => flushSync(changer))
  // Une transition interrompue par une autre n'est pas une erreur.
  t.ready.catch(() => {})
  t.finished.catch(() => {})
}
