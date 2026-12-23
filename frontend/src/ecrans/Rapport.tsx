import React, { useState } from 'react'
import { Printer, X } from 'lucide-react'

import { reference } from '../codii/BoutonSource'
import { Entete } from '../codii/Entete'
import { IconeSeverite, SEVERITES } from '../codii/Severite'
import { useCompteur } from '../codii/mouvement'
import { fr } from '../codii/theme'
import type { Alerte, Rapport as Depot } from '../types'
import { CarteModules } from './rapport/CarteModules'
import { DetailAlerte } from './rapport/DetailAlerte'

type Props = {
  depot: Depot
  theme: string
  onBasculer: () => void
  onAccueil: () => void
  onChat: (alerte?: Alerte) => void
  onCriteres: () => void
  /** Garde un correctif obtenu à la demande. */
  onModifier: (alerte: Alerte) => void
}

export function Rapport({ depot, theme, onBasculer, onAccueil, onChat, onCriteres, onModifier }: Props) {
  const [filtre, setFiltre] = useState('Toutes')
  const [moduleId, setModuleId] = useState<string | null>(null)
  const [alerteId, setAlerteId] = useState(depot.alertes[0]?.id)
  const [survol, setSurvol] = useState<string | null>(null)
  const survole = depot.modules.find((m) => m.id === survol)
  const note = useCompteur(depot.note)

  const toutes = depot.alertes
  const choisi = depot.modules.find((m) => m.id === moduleId)
  const duModule = toutes.filter((a) => !choisi || choisi.fichiers.includes(a.fichier))
  const visibles = duModule.filter((a) => filtre === 'Toutes' || a.severite === filtre)
  const alerte = visibles.find((a) => a.id === alerteId) ?? visibles[0]

  return (
    <div data-theme={theme} className="min-h-screen bg-fond font-sans text-texte">
      <Entete theme={theme} onBasculer={onBasculer} depot={depot.nom} vue="rapport" onAccueil={onAccueil} onChat={() => onChat()} onCriteres={onCriteres} />

        <main className="mx-auto max-w-[1280px] px-4 pb-16 sm:px-6">
          <p className="hidden text-2xl font-semibold print:block">
            Audit de {depot.proprietaire}/{depot.nom}, version {depot.commit}
          </p>
          <div className="grid gap-10 py-8 lg:grid-cols-[1fr_500px] lg:gap-14">
            <section aria-labelledby="verdict">
              <div className="flex flex-wrap items-end gap-x-6 gap-y-3">
                <p className="text-[7rem] leading-[0.8] font-semibold tracking-[-0.05em] tabular-nums sm:text-[9rem]">
                  {/* La note finale, transparente, réserve la place : rien ne bouge pendant la montée. */}
                  <span className="relative inline-block">
                    <span className="opacity-0">{depot.note}</span>
                    <span aria-hidden className="absolute inset-y-0 right-0">{note}</span>
                  </span>
                  <span className="ml-2 text-2xl font-normal tracking-normal text-discret">/100</span>
                </p>
              </div>
              <h1 id="verdict" className="mt-7 text-3xl leading-tight font-semibold tracking-[-0.02em]">
                {depot.verdict}
              </h1>
              <p className="mt-2 max-w-[60ch] text-lg leading-snug text-doux">
                {fr(depot.resume)}
              </p>
              <dl className="mt-6 grid gap-5 sm:grid-cols-3">
                {Object.entries(depot.scores).map(([nom, valeur], i) => {
                  return (
                    <div key={nom}>
                      <dt className="text-doux">{nom}</dt>
                      <dd className="text-xl font-semibold tabular-nums">{valeur}</dd>
                      <div aria-hidden className="mt-1 h-1.5 overflow-hidden rounded-full bg-relief">
                        <div
                          key={depot.id}
                          className="remplir h-full rounded-full bg-texte"
                          style={{ width: `${valeur}%`, '--delai': `${200 + i * 120}ms` } as React.CSSProperties}
                        />
                      </div>
                    </div>
                  )
                })}
              </dl>
            </section>
            <CarteModules modules={depot.modules} alertes={toutes} choix={moduleId} onChoix={setModuleId} onSurvol={setSurvol} />
          </div>

          <section aria-labelledby="titre-alertes" className="border-t border-bord pt-6">
            <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
              <h2 id="titre-alertes" className="text-2xl font-semibold tracking-tight">
                Alertes{choisi ? ` du module ${choisi.id}` : ''}
              </h2>
              <div role="group" aria-label="Filtrer par sévérité" className="flex flex-wrap gap-1.5">
                {['Toutes', ...SEVERITES].map((nom) => {
                  const nombre = nom === 'Toutes' ? duModule.length : duModule.filter((a) => a.severite === nom).length
                  const actif = filtre === nom
                  return (
                    <button
                      key={nom}
                      type="button"
                      aria-pressed={actif}
                      onClick={() => setFiltre(nom)}
                      className={`flex h-10 items-center gap-1.5 rounded-full border px-3.5 font-medium whitespace-nowrap transition-colors duration-150 ${
                        actif ? 'border-texte bg-relief' : 'border-bord hover:border-controle'
                      }`}
                    >
                      {nom !== 'Toutes' && <IconeSeverite severite={nom as (typeof SEVERITES)[number]} className="size-4" />}
                      {nom}
                      <span className="text-discret tabular-nums">{nombre}</span>
                    </button>
                  )
                })}
              </div>
              <button type="button" onClick={() => window.print()} className="flex h-10 items-center gap-2 rounded-lg border border-controle px-3.5 font-medium transition-colors duration-150 hover:bg-relief lg:ml-auto print:hidden">
                <Printer aria-hidden className="size-4" />
                Enregistrer en PDF
              </button>
              {choisi && (
                <button type="button" onClick={() => setModuleId(null)} className="flex h-10 items-center gap-1.5 text-doux underline underline-offset-4 hover:text-texte">
                  <X aria-hidden className="size-4" />
                  Voir tous les modules
                </button>
              )}
            </div>

            {depot.nombreAlertes > toutes.length && (
              <p className="mt-3 text-doux">
                Les {toutes.length} alertes les plus graves sont affichées, sur {depot.nombreAlertes} trouvées.
              </p>
            )}
            {!alerte ? (
              <div className="py-14">
                <p className="text-xl font-semibold">Aucune alerte ici</p>
                <p className="mt-1 text-doux">
                  {toutes.length === 0
                    ? 'Vous pouvez tout de même poser une question sur le code.'
                    : 'Aucune alerte ne correspond à cette sélection.'}
                </p>
                <button
                  type="button"
                  onClick={() => {
                    if (toutes.length === 0) return onChat()
                    setFiltre('Toutes')
                    setModuleId(null)
                  }}
                  className="mt-4 h-11 rounded-lg border border-controle px-5 font-medium transition-colors duration-150 hover:bg-relief"
                >
                  {toutes.length === 0 ? 'Interroger le code' : 'Afficher toutes les alertes'}
                </button>
              </div>
            ) : (
              <div className="mt-5 grid gap-10 lg:grid-cols-[360px_1fr] print:hidden">
                <ul className="lg:max-h-[760px] lg:overflow-y-auto lg:pr-1">
                  {visibles.map((a) => {
                    const actif = a.id === alerte.id
                    return (
                      <li
                        key={a.id}
                        className={`transition-opacity duration-200 ${survole && !survole.fichiers.includes(a.fichier) ? 'opacity-35' : ''}`}
                      >
                        <button
                          type="button"
                          aria-pressed={actif}
                          onClick={() => setAlerteId(a.id)}
                          className={`flex w-full gap-3 rounded-lg px-3 py-3 text-left transition-colors duration-150 ${
                            actif ? 'bg-relief' : 'hover:bg-surface'
                          }`}
                        >
                          <IconeSeverite severite={a.severite} className="mt-0.5 size-5" />
                          <span className="min-w-0">
                            <span className="block text-lg leading-snug font-medium">{a.titre}</span>
                            <span className="block text-doux">
                              {a.severite}, <span className="font-mono text-[13px] break-all">{reference(a)}</span>
                            </span>
                          </span>
                        </button>
                        {actif && (
                          <div className="px-1 pt-4 pb-8 lg:hidden">
                            <DetailAlerte key={a.id} depot={depot} alerte={a} onModifier={onModifier} onInterroger={() => onChat(a)} />
                          </div>
                        )}
                      </li>
                    )
                  })}
                </ul>
                <div className="hidden min-w-0 lg:block">
                  <DetailAlerte key={alerte.id} depot={depot} alerte={alerte} onModifier={onModifier} onInterroger={() => onChat(alerte)} />
                </div>
              </div>
            )}
            {/* Version imprimée : chaque alerte avec son explication et sa solution. */}
            <ol className="mt-5 hidden print:block">
              {visibles.map((a) => (
                <li key={a.id} className="break-inside-avoid border-t border-bord py-4">
                  <p className="text-lg font-semibold">{a.titre}</p>
                  <p>{a.severite}, <span className="font-mono text-[12px]">{reference(a)}</span></p>
                  <p className="mt-1">{fr(a.risque)}</p>
                  <p className="mt-1"><strong>Comment Codii l’a trouvé :</strong> {fr(a.detection ?? '')}</p>
                  <p className="mt-1"><strong>Comment le corriger :</strong> {fr(a.solution ?? '')}</p>
                  {a.correctif && <pre className="mt-2 font-mono text-[11px] whitespace-pre-wrap">{a.correctif}</pre>}
                </li>
              ))}
            </ol>
          </section>
        </main>
    </div>
  )
}
