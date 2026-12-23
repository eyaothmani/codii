import React, { useLayoutEffect, useState } from 'react'

type Trace = { x1: number; y1: number; x2: number; y2: number; coude: number; haut: number; bas: number }

type Props = {
  /** Contient la source active et le cadre [data-code]. Doit être en position relative. */
  zone: React.RefObject<HTMLElement | null>
  cle: React.Key
  delai?: number
}

/** Le trait qui relie la source active aux lignes qu'elle cite. Suit le défilement des deux côtés. */
export function LienPreuve({ zone, cle, delai = 0 }: Props) {
  const [trace, setTrace] = useState<Trace | null>(null)

  useLayoutEffect(() => {
    const z = zone.current
    if (!z) return
    const mesurer = () => {
      const source = z.querySelector('[data-source-active]')
      const code = z.querySelector('[data-code]')
      const lignes = z.querySelectorAll('[data-code] [data-surligne]')
      if (!source || !code || !lignes.length) return setTrace(null)
      const o = z.getBoundingClientRect()
      const s = source.getBoundingClientRect()
      const c = (lignes[0].closest('[role=region]') ?? code).getBoundingClientRect()
      const y1 = (s.top + s.bottom) / 2
      const fil = source.closest('[data-fil]')?.getBoundingClientRect()
      if (fil && (y1 < fil.top || y1 > fil.bottom)) return setTrace(null)
      const borner = (y: number) => Math.min(c.bottom - 4, Math.max(c.top + 4, y))
      const haut = borner(lignes[0].getBoundingClientRect().top)
      const bas = borner(lignes[lignes.length - 1].getBoundingClientRect().bottom)
      setTrace({
        x1: s.right - o.left,
        y1: y1 - o.top,
        x2: c.left - o.left,
        y2: (haut + bas) / 2 - o.top,
        coude: c.left - o.left - Math.min(14, (c.left - s.right) / 2),
        haut: haut - o.top,
        bas: bas - o.top,
      })
    }
    mesurer()
    const observateur = new ResizeObserver(mesurer)
    observateur.observe(z)
    z.addEventListener('scroll', mesurer, true)
    document.fonts?.ready.then(mesurer)
    return () => {
      observateur.disconnect()
      z.removeEventListener('scroll', mesurer, true)
    }
  }, [zone, cle])

  if (!trace) return null
  const { x1, y1, x2, y2, coude, haut, bas } = trace
  const descend = y2 >= y1
  const style = (s: React.CSSProperties, rang: number) =>
    ({ ...s, '--delai': `${delai + rang * 90}ms` }) as React.CSSProperties

  return (
    <div key={cle} aria-hidden className="pointer-events-none absolute inset-0 z-20 hidden lg:block">
      <span
        className="tirer-x absolute h-0.5 origin-left bg-lien"
        style={style({ left: x1, top: y1 - 1, width: Math.max(0, coude - x1) + 1 }, 0)}
      />
      <span
        className={`tirer-y absolute w-0.5 bg-lien ${descend ? 'origin-top' : 'origin-bottom'}`}
        style={style({ left: coude - 1, top: Math.min(y1, y2) - 1, height: Math.abs(y2 - y1) + 2 }, 1)}
      />
      <span
        className="tirer-x absolute h-0.5 origin-left bg-lien"
        style={style({ left: coude, top: y2 - 1, width: Math.max(0, x2 - coude) + 2 }, 2)}
      />
      <span
        className="tirer-y absolute w-1 bg-lien"
        style={style({ left: x2, top: haut, height: bas - haut }, 3)}
      />
    </div>
  )
}
