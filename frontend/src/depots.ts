import { useEffect, useState } from 'react'

import { lireFichier } from './api'
import { boutiqueApi } from './exemples/boutique-api'
import { gestionTaches } from './exemples/gestion-taches'
import { meteoCli } from './exemples/meteo-cli'
import { EXPLICATIONS } from './exemples/explications'
import type { Alerte, Depot, Echange, Rapport, Resume } from './types'

export const EXEMPLES: Depot[] = [boutiqueApi, gestionTaches, meteoCli]

const trouver = (id: string) => EXEMPLES.find((d) => d.id === id)

export function exemple(id: string): Rapport | undefined {
  const d = trouver(id)
  return (
    d && {
      ...d,
      alertes: d.alertes.map((a) => ({ ...a, ...EXPLICATIONS[a.id] })),
      chemins: d.fichiers.map((f) => f.chemin),
      suggestions: d.questions.map((q) => q.question),
      nombreAlertes: d.alertes.length,
      exemple: true,
    }
  )
}

export const RESUMES_EXEMPLES: Resume[] = EXEMPLES.map((d) => ({
  id: d.id,
  nom: d.nom,
  description: d.description,
  note: d.note,
  nombre: d.alertes.length,
  pire: d.alertes[0].severite,
}))

export function exempleDepuisUrl(url: string) {
  const propre = url.trim().toLowerCase().replace(/\/$/, '').replace(/\.git$/, '')
  return EXEMPLES.find((d) => propre.endsWith(`github.com/${d.proprietaire}/${d.nom}`))
}

export function contenuDe(depot: Depot, chemin: string) {
  return depot.fichiers.find((f) => f.chemin === chemin)?.contenu ?? ''
}

const cache = new Map<string, Promise<string>>()

function charger(depot: string, chemin: string) {
  const cle = `${depot} ${chemin}`
  let promesse = cache.get(cle)
  if (!promesse) {
    promesse = lireFichier(depot, chemin)
    promesse.catch(() => cache.delete(cle))
    cache.set(cle, promesse)
    if (cache.size > 60) cache.delete(cache.keys().next().value!)
  }
  return promesse
}

export type Contenu = { etat: 'charge' | 'chargement' | 'erreur'; texte: string }

/** Contenu d'un fichier : immédiat pour un exemple, demandé au serveur sinon. */
export function useContenu(depot: Rapport, chemin: string): Contenu {
  const local = depot.exemple ? contenuDe(trouver(depot.id)!, chemin) : null
  const cle = `${depot.id} ${chemin}`
  const [recu, setRecu] = useState<{ cle: string; contenu: Contenu } | null>(null)
  useEffect(() => {
    if (local !== null) return
    let actuel = true
    charger(depot.id, chemin).then(
      (texte) => actuel && setRecu({ cle, contenu: { etat: 'charge', texte } }),
      () => actuel && setRecu({ cle, contenu: { etat: 'erreur', texte: '' } })
    )
    return () => {
      actuel = false
    }
  }, [local, depot.id, chemin, cle])
  if (local !== null) return { etat: 'charge', texte: local }
  return recu?.cle === cle ? recu.contenu : { etat: 'chargement', texte: '' }
}

const sansAccent = (s: string) => s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '')

/** Réponse préparée d'un dépôt d'exemple. Sans preuve, Codii n'affirme rien. */
export function repondreExemple(id: string, question: string): Omit<Echange, 'id'> {
  const questions = trouver(id)?.questions ?? []
  const q = sansAccent(question)
  let meilleur = { score: 0, index: -1 }
  questions.forEach((candidate, index) => {
    const score =
      candidate.question === question ? 100 : candidate.mots.filter((m) => q.includes(sansAccent(m))).length
    if (score > meilleur.score) meilleur = { score, index }
  })
  if (meilleur.index < 0) return { question, statut: 'sans-preuve' }
  const { reponse, sources } = questions[meilleur.index]
  return { question, statut: 'ok', reponse, sources }
}

export function echangeDepuisAlerte(alerte: Alerte): Omit<Echange, 'id'> {
  return {
    question: `Pourquoi signaler « ${alerte.titre} » ?`,
    statut: 'ok',
    reponse: [alerte.risque, alerte.solution].filter(Boolean).join(' '),
    sources: [{ fichier: alerte.fichier, debut: alerte.debut, fin: alerte.fin, note: 'Les lignes en cause' }],
  }
}
