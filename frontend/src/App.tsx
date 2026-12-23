import { useCallback, useEffect, useState } from 'react'

import { transition } from './codii/mouvement'
import { echangeDepuisAlerte } from './depots'
import { Accueil } from './ecrans/Accueil'
import { Analyse } from './ecrans/Analyse'
import { AvecDepot } from './ecrans/AvecDepot'
import { Chat } from './ecrans/Chat'
import { Criteres } from './ecrans/Criteres'
import { Rapport } from './ecrans/Rapport'
import type { Alerte, Critere, Echange } from './types'

type Theme = 'sombre' | 'clair'

function themeEnregistre(): Theme {
  try {
    return localStorage.getItem('codii-theme') === 'clair' ? 'clair' : 'sombre'
  } catch {
    return 'sombre'
  }
}

/** Adresses : / , /analyse/:id , /depot/:id , /depot/:id/questions , /depot/:id/criteres */
function useChemin(): [string, (vers: string) => void] {
  const [chemin, setChemin] = useState(window.location.pathname)
  useEffect(() => {
    const revenir = () => setChemin(window.location.pathname)
    window.addEventListener('popstate', revenir)
    return () => window.removeEventListener('popstate', revenir)
  }, [])
  const aller = useCallback((vers: string) => {
    window.history.pushState(null, '', vers)
    transition(() => {
      setChemin(vers)
      window.scrollTo(0, 0)
    })
  }, [])
  return [chemin, aller]
}

function decoder(partie: string | undefined) {
  try {
    return decodeURIComponent(partie ?? '')
  } catch {
    return ''
  }
}

export function App() {
  const [chemin, aller] = useChemin()
  const [theme, setTheme] = useState(themeEnregistre)
  const [echanges, setEchanges] = useState<Record<string, Echange[]>>({})

  const [criteres, setCriteres] = useState<Record<string, Critere[]>>({})

  useEffect(() => {
    document.documentElement.dataset.theme = theme
    try {
      localStorage.setItem('codii-theme', theme)
    } catch {
      // Stockage refusé : le thème vaut pour cette visite seulement.
    }
  }, [theme])

  const commun = {
    theme,
    onBasculer: () => setTheme((t) => (t === 'sombre' ? 'clair' : 'sombre')),
    onAccueil: () => aller('/'),
  }
  const [, ecran, brut, vue] = chemin.split('/')
  const id = decoder(brut)
  const depot = (d: string) => `/depot/${encodeURIComponent(d)}`

  if (ecran === 'analyse' && id) {
    return <Analyse key={id} {...commun} id={id} onTermine={(d) => aller(depot(d))} />
  }
  if (ecran === 'depot' && id) {
    return (
      <AvecDepot key={id} {...commun} id={id}>
        {(rapport, modifier) =>
          vue === 'criteres' ? (
            <Criteres
              {...commun}
              depot={rapport}
              criteres={criteres[id] ?? []}
              onCriteres={(liste) => setCriteres((tous) => ({ ...tous, [id]: liste }))}
              onRapport={() => aller(depot(id))}
              onChat={() => aller(`${depot(id)}/questions`)}
            />
          ) : vue === 'questions' ? (
            <Chat
              {...commun}
              depot={rapport}
              echanges={echanges[id] ?? []}
              onEchanges={(liste) => setEchanges((tous) => ({ ...tous, [id]: liste }))}
              onRapport={() => aller(depot(id))}
              onCriteres={() => aller(`${depot(id)}/criteres`)}
            />
          ) : (
            <Rapport
              {...commun}
              depot={rapport}
              onModifier={modifier}
              onCriteres={() => aller(`${depot(id)}/criteres`)}
              onChat={(alerte?: Alerte) => {
                if (alerte) {
                  setEchanges((tous) => {
                    const liste = tous[id] ?? []
                    const suivant = (liste[liste.length - 1]?.id ?? 0) + 1
                    return { ...tous, [id]: [...liste, { id: suivant, ...echangeDepuisAlerte(alerte) }] }
                  })
                }
                aller(`${depot(id)}/questions`)
              }}
            />
          )
        }
      </AvecDepot>
    )
  }
  return (
    <Accueil
      {...commun}
      onAnalyser={(analyse) => aller(`/analyse/${encodeURIComponent(analyse)}`)}
      onOuvrir={(d) => aller(depot(d))}
    />
  )
}
