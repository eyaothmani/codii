import { useEffect, useState } from 'react'

/** Thème piloté par le prototype, ou autonome quand l'écran est ouvert seul. */
export function useTheme(
  initial: string,
  onTheme?: (theme: string) => void
): [string, () => void] {
  const [theme, setTheme] = useState(initial)
  useEffect(() => setTheme(initial), [initial])
  return [
    theme,
    () => {
      const suivant = theme === 'sombre' ? 'clair' : 'sombre'
      setTheme(suivant)
      onTheme?.(suivant)
    },
  ]
}

/** Espaces insécables devant la ponctuation double, à la française. */
export function fr(texte: string) {
  return texte.replace(/ ([?!:;»])/g, '\u00a0$1').replace(/« /g, '«\u00a0')
}
