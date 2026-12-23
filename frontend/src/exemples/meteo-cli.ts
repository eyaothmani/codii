import type { Depot } from '../types'

const CLI = `"""Commande meteo : affiche les prévisions d'une ville."""

import argparse

from meteo.client import previsions


def afficher(donnees):
    for jour in donnees["jours"]:
        print(jour["date"], jour["min"], jour["max"], jour["ciel"])


def main():
    analyseur = argparse.ArgumentParser(prog="meteo")
    analyseur.add_argument("ville")
    options = analyseur.parse_args()
    afficher(previsions(options.ville))`

const CLIENT = `"""Appels à l'API météo."""

import requests

from meteo.cache import ecrire, lire

URL = "https://api.exemple-meteo.fr/v1/previsions"


def previsions(ville):
    connues = lire(ville)
    if connues:
        return connues
    reponse = requests.get(URL, params={"ville": ville})
    reponse.raise_for_status()
    donnees = reponse.json()
    ecrire(ville, donnees)
    return donnees`

const CACHE = `"""Cache local des prévisions, valable trente minutes."""

import json
import time
from pathlib import Path

DOSSIER = Path.home() / ".cache" / "meteo-cli"
DUREE = 30 * 60


def chemin(ville):
    return DOSSIER / f"{ville.lower()}.json"


def lire(ville):
    fichier = chemin(ville)
    if not fichier.exists():
        return None
    if time.time() - fichier.stat().st_mtime > DUREE:
        return None
    return json.loads(fichier.read_text(encoding="utf-8"))


def ecrire(ville, donnees):
    DOSSIER.mkdir(parents=True, exist_ok=True)
    chemin(ville).write_text(json.dumps(donnees), encoding="utf-8")`

export const meteoCli: Depot = {
  id: 'meteo-cli',
  proprietaire: 'atelier-nord',
  nom: 'meteo-cli',
  description: 'Prévisions météo dans le terminal, en Python',
  commit: '2ad70fe',
  note: 89,
  verdict: 'Prêt, à deux détails près',
  resume:
    'Trois modules, chacun avec un rôle clair. Il manque une limite de temps sur l’appel réseau et un contrôle du nom de ville.',
  scores: { Architecture: 95, Sécurité: 86, Qualité: 87 },
  fichiers: [
    { chemin: 'meteo/cache.py', contenu: CACHE },
    { chemin: 'meteo/cli.py', contenu: CLI },
    { chemin: 'meteo/client.py', contenu: CLIENT },
  ],
  alertes: [
    {
      id: 'delai',
      severite: 'Moyen',
      categorie: 'Qualité',
      titre: 'Appel réseau sans limite de temps',
      fichier: 'meteo/client.py',
      debut: 14,
      fin: 14,
      risque:
        'Si le service météo ne répond pas, la commande reste bloquée sans message. Avec une limite de dix secondes, elle échoue proprement.',
      correctif: '    reponse = requests.get(URL, params={"ville": ville}, timeout=10)',
    },
    {
      id: 'nom-fichier',
      severite: 'Faible',
      categorie: 'Sécurité',
      titre: 'Nom de ville utilisé comme nom de fichier',
      fichier: 'meteo/cache.py',
      debut: 11,
      fin: 12,
      risque:
        'Une ville saisie avec des barres obliques écrit hors du dossier de cache. Le risque est faible, car l’utilisateur agit sur sa propre machine.',
      correctif: `def chemin(ville):
    nom = "".join(c for c in ville.lower() if c.isalnum() or c == "-")
    return DOSSIER / f"{nom}.json"`,
    },
  ],
  modules: [
    { id: 'cli', role: 'Lecture de la commande et affichage', colonne: 1, rangee: 0, fichiers: ['meteo/cli.py'], depend: ['client'] },
    { id: 'client', role: 'Appels à l’API météo', colonne: 1, rangee: 1, fichiers: ['meteo/client.py'], depend: ['cache'] },
    { id: 'cache', role: 'Prévisions gardées trente minutes', colonne: 1, rangee: 2, fichiers: ['meteo/cache.py'], depend: [] },
  ],
  questions: [
    {
      question: 'Combien de temps les prévisions sont-elles gardées ?',
      mots: ['cache', 'temps', 'garde', 'duree', 'minute'],
      reponse:
        'Trente minutes. Au-delà, le fichier est ignoré et les prévisions sont demandées de nouveau au service.',
      sources: [
        { fichier: 'meteo/cache.py', debut: 19, fin: 20, note: 'Fichier trop ancien ignoré' },
        { fichier: 'meteo/cache.py', debut: 8, fin: 8, note: 'Durée fixée à trente minutes' },
      ],
    },
    {
      question: 'Que se passe-t-il si le service météo est en panne ?',
      mots: ['panne', 'erreur', 'service', 'reseau', 'api'],
      reponse:
        'Une erreur HTTP interrompt la commande. Une absence de réponse, elle, la bloque sans limite de temps.',
      sources: [
        { fichier: 'meteo/client.py', debut: 14, fin: 15, note: 'Appel et contrôle de la réponse' },
      ],
    },
  ],
}
