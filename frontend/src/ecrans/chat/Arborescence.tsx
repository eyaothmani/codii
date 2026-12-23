import { useState } from 'react'
import { ChevronRight } from 'lucide-react'

type Props = {
  chemins: string[]
  actif: string
  onOuvrir: (chemin: string) => void
  className?: string
}

export function Arborescence({ chemins, actif, onOuvrir, className = '' }: Props) {
  const [replies, setReplies] = useState<string[]>([])
  const dossiers = [...new Set(chemins.filter((c) => c.includes('/')).map((c) => c.split('/')[0]))]
  const fichier = (chemin: string, retrait: string) => (
    <li key={chemin}>
      <button
        type="button"
        aria-current={chemin === actif ? 'true' : undefined}
        onClick={() => onOuvrir(chemin)}
        className={`flex h-11 w-full items-center truncate rounded-md text-left transition-colors duration-150 lg:h-8 ${retrait} ${
          chemin === actif ? 'bg-relief text-texte' : 'text-doux hover:text-texte'
        }`}
      >
        {chemin.split('/').pop()}
      </button>
    </li>
  )
  return (
    <nav aria-label="Fichiers du dépôt" className={`p-2 font-mono text-[13px] ${className}`}>
      <ul>
        {dossiers.map((dossier) => {
          // Le dossier du fichier ouvert reste déplié, pour toujours situer la source.
          const ouvert = !replies.includes(dossier) || actif.startsWith(`${dossier}/`)
          return (
            <li key={dossier}>
              <button
                type="button"
                aria-expanded={ouvert}
                onClick={() =>
                  setReplies((r) => (r.includes(dossier) ? r.filter((d) => d !== dossier) : [...r, dossier]))
                }
                className="flex h-11 w-full items-center gap-1 rounded-md px-1 text-left text-discret hover:text-texte lg:h-8"
              >
                <ChevronRight aria-hidden className={`size-4 transition-transform duration-150 ease-out ${ouvert ? 'rotate-90' : ''}`} />
                {dossier}
              </button>
              {ouvert && (
                <ul>{chemins.filter((c) => c.startsWith(`${dossier}/`)).map((c) => fichier(c, 'pl-7 pr-2'))}</ul>
              )}
            </li>
          )
        })}
        {chemins.filter((c) => !c.includes('/')).map((c) => fichier(c, 'px-2'))}
      </ul>
    </nav>
  )
}
