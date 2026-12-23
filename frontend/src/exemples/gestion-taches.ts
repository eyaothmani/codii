import type { Depot } from '../types'

const APP = `import express from 'express'
import { listerTaches, supprimerTache, terminerTache } from './taches.js'
import { exigerConnexion } from './acces.js'

const app = express()
app.use(express.json())

app.get('/projets/:id/taches', exigerConnexion, async (req, res) => {
  res.json(await listerTaches(req.params.id))
})

app.post('/taches/:id/terminer', exigerConnexion, async (req, res) => {
  await terminerTache(req.params.id)
  res.sendStatus(204)
})

app.delete('/taches/:id', async (req, res) => {
  await supprimerTache(req.params.id)
  res.sendStatus(204)
})

app.listen(3000)`

const ACCES = `import jwt from 'jsonwebtoken'

export function exigerConnexion(req, res, suite) {
  const jeton = req.headers.authorization?.replace('Bearer ', '')
  try {
    req.utilisateur = jwt.verify(jeton, process.env.JWT_SECRET)
    suite()
  } catch {
    res.status(401).json({ erreur: 'Connexion requise' })
  }
}`

const TACHES = `import { base } from './base.js'

export function listerTaches(projetId) {
  return base.all('SELECT * FROM taches WHERE projet = ?', [projetId])
}

export function terminerTache(id) {
  return base.run('UPDATE taches SET faite = 1 WHERE id = ?', [id])
}

export function supprimerTache(id) {
  return base.run('DELETE FROM taches WHERE id = ?', [id])
}`

const BASE = `import { open } from 'sqlite'
import sqlite3 from 'sqlite3'

export const base = await open({
  filename: process.env.FICHIER_BASE ?? 'taches.db',
  driver: sqlite3.Database,
})`

const LISTE = `import { recupererTaches } from './api.js'

export async function afficherListe(element, projetId) {
  const taches = await recupererTaches(projetId)
  element.innerHTML = taches
    .map((tache) => \`<li>\${tache.titre}</li>\`)
    .join('')
}`

const API = `export async function recupererTaches(projetId) {
  const reponse = await fetch(\`/projets/\${projetId}/taches\`)
  if (!reponse.ok) throw new Error('Liste indisponible')
  return reponse.json()
}`

export const gestionTaches: Depot = {
  id: 'gestion-taches',
  proprietaire: 'atelier-nord',
  nom: 'gestion-taches',
  description: 'Suivi de tâches par projet, Express et SQLite',
  commit: 'b41e907',
  note: 71,
  verdict: 'Sain, avec deux portes à fermer',
  resume:
    'Le code est court et lisible. Une route de suppression oublie de vérifier la connexion, et la liste affiche les titres sans les neutraliser.',
  scores: { Architecture: 84, Sécurité: 52, Qualité: 80 },
  fichiers: [
    { chemin: 'client/api.js', contenu: API },
    { chemin: 'client/liste.js', contenu: LISTE },
    { chemin: 'serveur/acces.js', contenu: ACCES },
    { chemin: 'serveur/app.js', contenu: APP },
    { chemin: 'serveur/base.js', contenu: BASE },
    { chemin: 'serveur/taches.js', contenu: TACHES },
  ],
  alertes: [
    {
      id: 'suppression',
      severite: 'Élevé',
      categorie: 'Sécurité',
      titre: 'Suppression sans connexion',
      fichier: 'serveur/app.js',
      debut: 17,
      fin: 20,
      risque:
        'Toutes les routes exigent une connexion, sauf celle-ci. N’importe qui peut effacer une tâche en devinant son numéro.',
      correctif: `app.delete('/taches/:id', exigerConnexion, async (req, res) => {
  await supprimerTache(req.params.id)
  res.sendStatus(204)
})`,
    },
    {
      id: 'html',
      severite: 'Élevé',
      categorie: 'Sécurité',
      titre: 'Titre de tâche injecté dans le HTML',
      fichier: 'client/liste.js',
      debut: 5,
      fin: 7,
      risque:
        'Un titre qui contient une balise est exécuté par le navigateur de tous les membres du projet. Avec textContent, il reste du texte.',
      correctif: `  const lignes = taches.map((tache) => {
    const ligne = document.createElement('li')
    ligne.textContent = tache.titre
    return ligne
  })
  element.replaceChildren(...lignes)`,
    },
    {
      id: 'port',
      severite: 'Faible',
      categorie: 'Qualité',
      titre: 'Port du serveur écrit en dur',
      fichier: 'serveur/app.js',
      debut: 22,
      fin: 22,
      risque:
        'La plupart des hébergeurs imposent leur propre port. L’application ne démarrera pas sans modifier le code.',
      correctif: 'app.listen(process.env.PORT ?? 3000)',
    },
  ],
  modules: [
    { id: 'client', role: 'Liste affichée dans le navigateur', colonne: 1, rangee: 0, fichiers: ['client/liste.js', 'client/api.js'], depend: ['app'] },
    { id: 'app', role: 'Routes Express', colonne: 1, rangee: 1, fichiers: ['serveur/app.js'], depend: ['acces', 'taches'] },
    { id: 'acces', role: 'Contrôle de la connexion', colonne: 0, rangee: 2, fichiers: ['serveur/acces.js'], depend: [] },
    { id: 'taches', role: 'Lecture et écriture des tâches', colonne: 2, rangee: 2, fichiers: ['serveur/taches.js'], depend: ['base'] },
    { id: 'base', role: 'Ouverture de SQLite', colonne: 2, rangee: 3, fichiers: ['serveur/base.js'], depend: [] },
  ],
  questions: [
    {
      question: 'Quelles routes exigent une connexion ?',
      mots: ['route', 'connexion', 'acces', 'jeton', 'authenti'],
      reponse:
        'La lecture et la clôture des tâches passent par exigerConnexion. La suppression ne l’appelle pas : elle est ouverte à tous.',
      sources: [
        { fichier: 'serveur/app.js', debut: 8, fin: 15, note: 'Routes protégées' },
        { fichier: 'serveur/app.js', debut: 17, fin: 20, note: 'Route sans contrôle' },
        { fichier: 'serveur/acces.js', debut: 3, fin: 11, note: 'Vérification du jeton' },
      ],
    },
    {
      question: 'Où les tâches sont-elles enregistrées ?',
      mots: ['tache', 'base', 'sqlite', 'enregistr', 'stock'],
      reponse:
        'Dans un fichier SQLite, dont l’emplacement vient d’une variable d’environnement. Toutes les requêtes utilisent des paramètres.',
      sources: [
        { fichier: 'serveur/base.js', debut: 4, fin: 7, note: 'Ouverture du fichier' },
        { fichier: 'serveur/taches.js', debut: 3, fin: 13, note: 'Requêtes paramétrées' },
      ],
    },
  ],
}
