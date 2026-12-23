import type { Critere } from '../types'

/** Vérification préparée pour boutique-api : montre l'écran sans serveur ni document. */
export const CRITERES_EXEMPLE: Critere[] = [
  {
    titre: 'Aucun mot de passe ne doit être écrit dans le code',
    detail: 'Les secrets viennent de l’environnement.',
    verdict: 'non',
    explication: 'Le mot de passe de la base est écrit en clair dans les réglages. Le secret des sessions, lui, vient bien de l’environnement.',
    amelioration: 'Lire DB_PASSWORD avec os.environ, comme SESSION_SECRET, puis changer le mot de passe déjà publié.',
    sources: [
      { fichier: 'config.py', debut: 11, fin: 11, note: 'Mot de passe en clair' },
      { fichier: 'config.py', debut: 13, fin: 13, note: 'Secret lu dans l’environnement' },
    ],
  },
  {
    titre: 'Les requêtes SQL utilisent des paramètres',
    detail: '',
    verdict: 'partiel',
    explication: 'La plupart des requêtes passent les valeurs à part. La recherche de commandes colle le statut directement dans la requête.',
    amelioration: 'Remplacer la f-string de rechercher_commandes par des emplacements %s.',
    sources: [
      { fichier: 'api/orders.py', debut: 17, fin: 20, note: 'Requête assemblée à la main' },
      { fichier: 'api/orders.py', debut: 9, fin: 12, note: 'Requête correcte' },
    ],
  },
  {
    titre: 'Une session expirée est refusée',
    detail: 'Durée maximale : une journée.',
    verdict: 'respecte',
    explication: 'Une session dépassée est supprimée et l’appel échoue. Elle vit huit heures, moins que la limite demandée.',
    sources: [
      { fichier: 'auth/session.py', debut: 55, fin: 57, note: 'Suppression puis refus' },
      { fichier: 'auth/session.py', debut: 11, fin: 11, note: 'Durée de huit heures' },
    ],
  },
  {
    titre: 'Le projet contient des tests automatisés',
    detail: '',
    verdict: 'non',
    explication: 'Aucun fichier de test n’apparaît dans le dépôt.',
    amelioration: 'Commencer par tester verifier_session et creer_commande, les deux fonctions les plus sensibles.',
    sources: [],
  },
  {
    titre: 'L’installation est documentée',
    detail: '',
    verdict: 'respecte',
    explication: 'Le README donne les variables à définir, les paquets à installer et la commande de lancement.',
    sources: [{ fichier: 'README.md', debut: 5, fin: 7, note: 'Étapes d’installation' }],
  },
  {
    titre: 'L’API répond en moins de 200 ms',
    detail: '',
    verdict: 'inverifiable',
    explication: 'Le code ne permet pas de mesurer un temps de réponse. Il faut un test de charge sur l’application en marche.',
    amelioration: 'Mesurer avec un outil comme k6 ou Locust.',
    sources: [],
  },
]
