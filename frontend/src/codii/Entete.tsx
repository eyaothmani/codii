import { Moon, Sun } from 'lucide-react'

import { Logo } from './Logo'

type Props = {
  theme: string
  onBasculer: () => void
  depot?: string
  /** Codii travaille : le logo bat. */
  actif?: boolean
  vue?: 'rapport' | 'chat' | 'criteres'
  onAccueil?: () => void
  onRapport?: () => void
  onChat?: () => void
  onCriteres?: () => void
}

export function Entete({ theme, onBasculer, depot, actif, vue, onAccueil, onRapport, onChat, onCriteres }: Props) {
  const Icone = theme === 'sombre' ? Sun : Moon
  const onglet = (actif: boolean) =>
    `h-10 flex-1 rounded-md px-3 text-base sm:px-4 font-medium whitespace-nowrap transition-colors duration-150 md:flex-none ${
      actif ? 'bg-relief text-texte' : 'text-doux hover:text-texte'
    }`
  return (
    <header className="flex shrink-0 flex-wrap items-center gap-x-5 gap-y-1 border-b border-bord px-4 py-2.5 sm:px-6">
      <button
        type="button"
        onClick={onAccueil}
        aria-label="Codii, retour à l’accueil"
        className="flex h-11 items-center rounded-md text-[1.75rem] font-bold tracking-tight"
      >
        <Logo actif={actif} />
      </button>
      {depot && <p className="min-w-0 truncate text-lg text-doux">{depot}</p>}
      {vue && (
        <nav aria-label="Vues du dépôt" className="order-last flex w-full gap-1 md:order-none md:ml-auto md:w-auto">
          <button type="button" aria-current={vue === 'rapport' ? 'page' : undefined} onClick={onRapport} className={onglet(vue === 'rapport')}>
            Rapport
          </button>
          <button type="button" aria-current={vue === 'chat' ? 'page' : undefined} onClick={onChat} className={onglet(vue === 'chat')}>
            <span className="sm:hidden">Questions</span>
            <span className="max-sm:hidden">Questions au code</span>
          </button>
          <button type="button" aria-current={vue === 'criteres' ? 'page' : undefined} onClick={onCriteres} className={onglet(vue === 'criteres')}>
            Mes critères
          </button>
        </nav>
      )}
      <button
        type="button"
        onClick={onBasculer}
        aria-label={theme === 'sombre' ? 'Passer au thème clair' : 'Passer au thème sombre'}
        className={`flex h-11 min-w-11 items-center justify-center gap-2 rounded-md px-2 text-doux transition-colors duration-150 hover:text-texte ${
          vue ? 'ml-auto md:ml-0' : 'ml-auto'
        }`}
      >
        <Icone aria-hidden className="size-5" />
        <span className="hidden sm:inline">{theme === 'sombre' ? 'Thème clair' : 'Thème sombre'}</span>
      </button>
    </header>
  )
}
