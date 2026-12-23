import type { Depot } from '../types'

const CONFIG = `"""Réglages de l'application."""

import os

ENV = os.getenv("ENV", "developpement")
DEBUG = ENV != "production"

DB_HOST = os.getenv("DB_HOST", "localhost")
DB_NAME = "boutique"
DB_USER = "boutique_app"
DB_PASSWORD = "Boutique2024!"

SESSION_SECRET = os.environ["SESSION_SECRET"]`

const SESSION = `"""Sessions : création, lecture et expiration des jetons."""

import hashlib
import hmac
import secrets
import time

from config import SESSION_SECRET
from db.connexion import ouvrir

DUREE_SESSION = 60 * 60 * 8  # huit heures


class SessionExpiree(Exception):
    """Le jeton existe mais sa durée de vie est dépassée."""


def signer(identifiant):
    return hmac.new(
        SESSION_SECRET.encode(),
        identifiant.encode(),
        hashlib.sha256,
    ).hexdigest()


def creer_session(client_id):
    identifiant = secrets.token_urlsafe(32)
    expire_a = int(time.time()) + DUREE_SESSION
    with ouvrir() as cnx:
        cnx.execute(
            "INSERT INTO sessions VALUES (%s, %s, %s)",
            (identifiant, client_id, expire_a),
        )
    return f"{identifiant}.{signer(identifiant)}"


def decouper(jeton):
    identifiant, _, signature = jeton.partition(".")
    return identifiant, signature


def verifier_session(jeton):
    identifiant, signature = decouper(jeton)
    if not hmac.compare_digest(signature, signer(identifiant)):
        return None

    with ouvrir() as cnx:
        ligne = cnx.execute(
            "SELECT client_id, expire_a FROM sessions WHERE id = %s",
            (identifiant,),
        ).fetchone()

    if ligne is None:
        return None
    if ligne["expire_a"] < time.time():
        supprimer_session(identifiant)
        raise SessionExpiree(identifiant)
    return ligne["client_id"]


def supprimer_session(identifiant):
    with ouvrir() as cnx:
        cnx.execute("DELETE FROM sessions WHERE id = %s", (identifiant,))`

const ORDERS = `"""Commandes : recherche et création."""

from auth.session import verifier_session
from db.connexion import ouvrir


def lister_commandes(client_id):
    with ouvrir() as cnx:
        return cnx.execute(
            "SELECT * FROM commandes WHERE client_id = %s",
            (client_id,),
        ).fetchall()


def rechercher_commandes(jeton, statut):
    client_id = verifier_session(jeton)
    requete = (
        f"SELECT * FROM commandes WHERE client_id = {client_id} "
        f"AND statut = '{statut}'"
    )
    with ouvrir() as cnx:
        return cnx.execute(requete).fetchall()


def creer_commande(jeton, articles):
    client_id = verifier_session(jeton)
    with ouvrir() as cnx:
        commande = cnx.execute(
            "INSERT INTO commandes (client_id) VALUES (%s) RETURNING id",
            (client_id,),
        ).fetchone()
        for article in articles:
            produit = cnx.execute(
                "SELECT prix FROM produits WHERE id = %s",
                (article["id"],),
            ).fetchone()
            ajouter_ligne(cnx, commande["id"], article, produit["prix"])
    return commande["id"]


def ajouter_ligne(cnx, commande_id, article, prix):
    cnx.execute(
        "INSERT INTO lignes VALUES (%s, %s, %s, %s)",
        (commande_id, article["id"], article["quantite"], prix),
    )`

const EXPORT = `"""Export des commandes au format CSV."""

import csv

from api.orders import lister_commandes

COLONNES = ["id", "statut", "total", "cree_le"]


def exporter_commandes(client_id, chemin):
    fichier = open(chemin, "w", newline="", encoding="utf-8")
    sortie = csv.DictWriter(fichier, COLONNES, extrasaction="ignore")
    sortie.writeheader()
    for commande in lister_commandes(client_id):
        sortie.writerow(commande)
    return chemin`

const ROUTES = `"""Routes HTTP de la boutique."""

from flask import Flask, jsonify, request

from api.export import exporter_commandes
from api.orders import creer_commande, rechercher_commandes
from auth.session import SessionExpiree, verifier_session

app = Flask(__name__)


def jeton_courant():
    return request.headers.get("Authorization", "")


@app.get("/commandes")
def commandes():
    statut = request.args.get("statut", "en_cours")
    return jsonify(rechercher_commandes(jeton_courant(), statut))


@app.post("/commandes")
def nouvelle_commande():
    numero = creer_commande(jeton_courant(), request.json["articles"])
    return jsonify(id=numero), 201


@app.get("/commandes/export")
def export():
    client_id = verifier_session(jeton_courant())
    return jsonify(fichier=exporter_commandes(client_id, "export.csv"))


@app.errorhandler(SessionExpiree)
def session_expiree(_):
    return jsonify(erreur="Session expirée"), 401`

const CONNEXION = `"""Connexion à la base PostgreSQL."""

import psycopg
from psycopg.rows import dict_row

from config import DB_HOST, DB_NAME, DB_PASSWORD, DB_USER


def ouvrir():
    return psycopg.connect(
        host=DB_HOST,
        dbname=DB_NAME,
        user=DB_USER,
        password=DB_PASSWORD,
        row_factory=dict_row,
    )`

const PANIER = `import { lirePanier } from './api.js'

const RAFRAICHISSEMENT = 5000

export function monterPanier(element) {
  async function rafraichir() {
    const panier = await lirePanier()
    element.textContent = \`\${panier.articles.length} articles\`
  }

  rafraichir()
  setInterval(rafraichir, RAFRAICHISSEMENT)
}

export function demonterPanier(element) {
  element.textContent = ''
}`

const API_JS = `export async function lirePanier() {
  const reponse = await fetch('/panier')
  if (!reponse.ok) throw new Error('Panier indisponible')
  return reponse.json()
}

export async function commander(articles) {
  const reponse = await fetch('/commandes', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ articles }),
  })
  return reponse.json()
}`

const README = `# boutique-api

API de commandes d'une petite boutique en ligne.

1. Définir SESSION_SECRET et DB_HOST
2. pip install flask psycopg
3. flask --app api.routes run`

export const boutiqueApi: Depot = {
  id: 'boutique-api',
  proprietaire: 'atelier-nord',
  nom: 'boutique-api',
  description: 'API de commandes en Python, panier en JavaScript',
  commit: '8f3c1d2',
  note: 54,
  verdict: 'À corriger avant la mise en ligne',
  resume:
    'Les modules sont bien séparés. Deux failles critiques exposent en revanche la base de données : un mot de passe publié et une requête SQL injectable.',
  scores: { Architecture: 78, Sécurité: 31, Qualité: 62 },
  fichiers: [
    { chemin: 'api/export.py', contenu: EXPORT },
    { chemin: 'api/orders.py', contenu: ORDERS },
    { chemin: 'api/routes.py', contenu: ROUTES },
    { chemin: 'auth/session.py', contenu: SESSION },
    { chemin: 'db/connexion.py', contenu: CONNEXION },
    { chemin: 'front/api.js', contenu: API_JS },
    { chemin: 'front/panier.js', contenu: PANIER },
    { chemin: 'config.py', contenu: CONFIG },
    { chemin: 'README.md', contenu: README },
  ],
  alertes: [
    {
      id: 'mot-de-passe',
      severite: 'Critique',
      categorie: 'Sécurité',
      titre: 'Mot de passe codé en dur',
      fichier: 'config.py',
      debut: 11,
      fin: 11,
      risque:
        'Le dépôt est public : n’importe qui peut lire ce mot de passe et tenter de se connecter à la base. Le supprimer du fichier ne suffit pas, car il reste dans l’historique Git. Il faut aussi le changer.',
      correctif: 'DB_PASSWORD = os.environ["DB_PASSWORD"]',
    },
    {
      id: 'sql',
      severite: 'Critique',
      categorie: 'Sécurité',
      titre: 'Requête SQL construite par f-string',
      fichier: 'api/orders.py',
      debut: 17,
      fin: 22,
      risque:
        'Le statut vient directement de l’URL et se retrouve collé dans la requête. Un visiteur peut y glisser du SQL et lire les commandes de tous les clients. Avec des paramètres, la base traite la valeur comme du texte, jamais comme du code.',
      correctif: `    with ouvrir() as cnx:
        return cnx.execute(
            "SELECT * FROM commandes "
            "WHERE client_id = %s AND statut = %s",
            (client_id, statut),
        ).fetchall()`,
    },
    {
      id: 'fichier-ouvert',
      severite: 'Élevé',
      categorie: 'Qualité',
      titre: 'Fichier ouvert jamais fermé',
      fichier: 'api/export.py',
      debut: 11,
      fin: 16,
      risque:
        'Chaque export laisse un fichier ouvert. Les dernières lignes du CSV peuvent manquer, et le serveur finit par refuser d’ouvrir de nouveaux fichiers. Le bloc with ferme le fichier même en cas d’erreur.',
      correctif: `    with open(chemin, "w", newline="", encoding="utf-8") as fichier:
        sortie = csv.DictWriter(fichier, COLONNES, extrasaction="ignore")
        sortie.writeheader()
        for commande in lister_commandes(client_id):
            sortie.writerow(commande)
    return chemin`,
    },
    {
      id: 'intervalle',
      severite: 'Moyen',
      categorie: 'Qualité',
      titre: 'setInterval sans clearInterval',
      fichier: 'front/panier.js',
      debut: 11,
      fin: 13,
      risque:
        'Le panier continue d’appeler le serveur toutes les cinq secondes après sa fermeture. Chaque réouverture ajoute une boucle de plus. La fonction renvoyée permet de l’arrêter.',
      correctif: `  rafraichir()
  const minuterie = setInterval(rafraichir, RAFRAICHISSEMENT)
  return () => clearInterval(minuterie)
}`,
    },
    {
      id: 'requetes-boucle',
      severite: 'Moyen',
      categorie: 'Architecture',
      titre: 'Une requête par article du panier',
      fichier: 'api/orders.py',
      debut: 32,
      fin: 37,
      risque:
        'Une commande de trente articles déclenche trente lectures de prix. La page ralentit à mesure que le panier grossit. Une seule lecture groupée suffit.',
      correctif: `        ids = [article["id"] for article in articles]
        produits = cnx.execute(
            "SELECT id, prix FROM produits WHERE id = ANY(%s)", (ids,)
        ).fetchall()
        prix = {p["id"]: p["prix"] for p in produits}
        for article in articles:
            ajouter_ligne(cnx, commande["id"], article, prix[article["id"]])`,
    },
    {
      id: 'journal',
      severite: 'Faible',
      categorie: 'Qualité',
      titre: 'Expiration de session non journalisée',
      fichier: 'api/routes.py',
      debut: 34,
      fin: 36,
      risque:
        'Quand un client se plaint d’être déconnecté, rien ne permet de vérifier ce qui s’est passé. Une ligne de journal suffit pour le savoir.',
      correctif: `@app.errorhandler(SessionExpiree)
def session_expiree(_):
    app.logger.info("Session expirée sur %s", request.path)
    return jsonify(erreur="Session expirée"), 401`,
    },
  ],
  modules: [
    { id: 'front', role: 'Panier affiché dans le navigateur', colonne: 1, rangee: 0, fichiers: ['front/panier.js', 'front/api.js'], depend: ['routes'] },
    { id: 'routes', role: 'Points d’entrée HTTP', colonne: 1, rangee: 1, fichiers: ['api/routes.py'], depend: ['auth', 'orders', 'export'] },
    { id: 'auth', role: 'Création et contrôle des sessions', colonne: 0, rangee: 2, fichiers: ['auth/session.py'], depend: ['config', 'db'] },
    { id: 'orders', role: 'Recherche et création des commandes', colonne: 1, rangee: 2, fichiers: ['api/orders.py'], depend: ['auth', 'db'] },
    { id: 'export', role: 'Export CSV des commandes', colonne: 2, rangee: 2, fichiers: ['api/export.py'], depend: ['orders'] },
    { id: 'config', role: 'Réglages et secrets', colonne: 0, rangee: 3, fichiers: ['config.py'], depend: [] },
    { id: 'db', role: 'Connexion à PostgreSQL', colonne: 1, rangee: 3, fichiers: ['db/connexion.py'], depend: ['config'] },
  ],
  questions: [
    {
      question: 'Comment une session est-elle vérifiée ?',
      mots: ['session', 'jeton', 'authenti', 'connexion client', 'expire'],
      reponse:
        'La signature du jeton est contrôlée avant toute lecture en base. La date d’expiration est lue ensuite : une session dépassée est supprimée et l’appel échoue. Les routes traduisent cet échec en erreur 401.',
      sources: [
        { fichier: 'auth/session.py', debut: 42, fin: 58, note: 'Contrôle complet du jeton' },
        { fichier: 'auth/session.py', debut: 18, fin: 23, note: 'Calcul de la signature' },
        { fichier: 'api/routes.py', debut: 34, fin: 36, note: 'Réponse 401 envoyée au client' },
      ],
    },
    {
      question: 'Où le mot de passe de la base est-il utilisé ?',
      mots: ['mot de passe', 'password', 'secret', 'config', 'base'],
      reponse:
        'Il est écrit en clair dans les réglages, puis lu à un seul endroit : l’ouverture de la connexion PostgreSQL. Le remplacer par une variable d’environnement ne demande donc qu’une ligne.',
      sources: [
        { fichier: 'config.py', debut: 11, fin: 11, note: 'Mot de passe écrit en clair' },
        { fichier: 'db/connexion.py', debut: 9, fin: 16, note: 'Seul endroit qui le lit' },
      ],
    },
    {
      question: 'Que se passe-t-il quand un client passe commande ?',
      mots: ['commande', 'client', 'article', 'prix', 'order'],
      reponse:
        'La session du client est vérifiée, la commande est créée, puis chaque article est ajouté avec le prix lu en base. Le prix envoyé par le navigateur n’est jamais utilisé.',
      sources: [
        { fichier: 'api/orders.py', debut: 25, fin: 38, note: 'Création de la commande' },
        { fichier: 'api/orders.py', debut: 41, fin: 45, note: 'Ajout d’un article' },
      ],
    },
    {
      question: 'Le panier se met-il à jour tout seul ?',
      mots: ['panier', 'intervalle', 'setinterval', 'rafraich', 'javascript'],
      reponse:
        'Oui, toutes les cinq secondes. Rien n’arrête cette boucle quand le panier est retiré de la page : c’est l’objet d’une alerte du rapport.',
      sources: [
        { fichier: 'front/panier.js', debut: 11, fin: 12, note: 'Boucle de rafraîchissement' },
        { fichier: 'front/panier.js', debut: 15, fin: 17, note: 'Fermeture sans arrêt de la boucle' },
      ],
    },
  ],
}
