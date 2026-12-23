/** Pour chaque alerte des dépôts d'exemple : comment elle a été trouvée et comment la corriger. */
export const EXPLICATIONS: Record<string, { detection: string; solution: string }> = {
  'mot-de-passe': {
    detection:
      'Codii cherche les variables dont le nom évoque un secret. Celle-ci s’appelle DB_PASSWORD et sa valeur est écrite dans le fichier.',
    solution: 'Changer le mot de passe de la base, puis lire le nouveau depuis une variable d’environnement.',
  },
  sql: {
    detection: 'Codii a repéré une requête construite avec une f-string au lieu de paramètres.',
    solution: 'Écrire des emplacements %s dans la requête et passer les valeurs à part, dans le second argument de execute.',
  },
  'fichier-ouvert': {
    detection: 'Codii a suivi la variable fichier : aucun bloc with et aucun appel à close() dans la fonction.',
    solution: 'Ouvrir le fichier dans un bloc with et écrire le CSV à l’intérieur.',
  },
  intervalle: {
    detection: 'Codii compte les appels dans le fichier : un setInterval, aucun clearInterval.',
    solution: 'Garder l’identifiant renvoyé par setInterval et rendre une fonction qui appelle clearInterval.',
  },
  'requetes-boucle': {
    detection: 'Codii a repéré une requête à l’intérieur d’une boucle sur les articles.',
    solution: 'Lire tous les prix en une seule requête avant la boucle.',
  },
  journal: {
    detection: 'Codii a repéré un gestionnaire d’erreur qui répond au client sans rien écrire dans le journal.',
    solution: 'Ajouter une ligne de journal avant de répondre.',
  },
  suppression: {
    detection: 'Codii compare les routes entre elles : les autres passent par exigerConnexion, pas celle-ci.',
    solution: 'Ajouter exigerConnexion à la route, comme sur les routes voisines.',
  },
  html: {
    detection: 'Codii a repéré une valeur saisie par l’utilisateur placée dans du HTML.',
    solution: 'Créer l’élément puis remplir son textContent : le navigateur affiche alors le titre comme du texte.',
  },
  port: {
    detection: 'Codii a repéré un numéro de port écrit directement dans l’appel à listen.',
    solution: 'Lire le port dans l’environnement et garder 3000 comme valeur par défaut.',
  },
  delai: {
    detection: 'Codii a repéré un appel à requests.get sans l’argument timeout.',
    solution: 'Ajouter un délai maximal en secondes.',
  },
  'nom-fichier': {
    detection: 'Codii a suivi la saisie : le nom de la ville arrive tel quel dans un chemin de fichier.',
    solution: 'Ne garder que les lettres et les chiffres avant de construire le chemin.',
  },
}
