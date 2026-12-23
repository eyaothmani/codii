"""Ce que l'interface dit de chaque règle du scanner : titre, catégorie, risque en clair, correctif automatique."""
from __future__ import annotations

import re
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Regle:
    titre: str
    categorie: str
    risque: str
    detection: str = "Le scanner a reconnu un motif connu sur cette ligne."
    solution: str = "Relire cette ligne dans son contexte avant de décider."


_SECRET = (
    "Toute personne qui a accès au dépôt peut lire cette valeur et s’en servir. La supprimer du fichier ne suffit pas, "
    "car elle reste dans l’historique Git. Il faut aussi la révoquer et la remplacer."
)
_FUITE_JS = "restent actifs après la fermeture du composant. Chaque réouverture en ajoute un de plus et la page ralentit."

REGLES: dict[str, Regle] = {
    "private-key": Regle("Clé privée dans le code", "Sécurité", _SECRET),
    "aws-access-key": Regle("Clé AWS dans le code", "Sécurité", _SECRET),
    "github-token": Regle("Jeton GitHub dans le code", "Sécurité", _SECRET),
    "anthropic-api-key": Regle("Clé Anthropic dans le code", "Sécurité", _SECRET),
    "openai-api-key": Regle("Clé OpenAI dans le code", "Sécurité", _SECRET),
    "slack-token": Regle("Jeton Slack dans le code", "Sécurité", _SECRET),
    "google-api-key": Regle("Clé Google dans le code", "Sécurité", _SECRET),
    "stripe-live-key": Regle("Clé Stripe de production dans le code", "Sécurité", _SECRET),
    "jwt": Regle("Jeton JWT dans le code", "Sécurité", _SECRET),
    "credentials-in-url": Regle("Identifiants dans une URL", "Sécurité", _SECRET),
    "hardcoded-credential": Regle("Identifiant codé en dur", "Sécurité", _SECRET),
    "token-in-localstorage": Regle(
        "Jeton stocké dans localStorage", "Sécurité",
        "N’importe quel script de la page peut lire localStorage. Une seule faille XSS suffit alors à voler la session. "
        "Un cookie HttpOnly n’est pas lisible par les scripts."),
    "eval-exec": Regle(
        "Code exécuté dynamiquement", "Sécurité",
        "Si une partie du texte exécuté vient d’un utilisateur, il peut faire exécuter ce qu’il veut au programme."),
    "unsafe-deserialization": Regle(
        "Désérialisation dangereuse", "Sécurité",
        "Ce format peut contenir des instructions. Lire un fichier piégé suffit à exécuter le code d’un attaquant. "
        "JSON ne transporte que des données."),
    "unsafe-yaml": Regle(
        "YAML chargé sans protection", "Sécurité",
        "Un fichier YAML piégé peut créer des objets Python et exécuter du code. Le chargeur sûr ne lit que des données."),
    "shell-injection": Regle(
        "Commande passée au shell", "Sécurité",
        "Si un morceau de la commande vient de l’extérieur, un caractère comme « ; » permet d’en ajouter une autre. "
        "Une liste d’arguments n’est jamais interprétée par le shell."),
    "sql-injection": Regle(
        "Requête SQL assemblée à la main", "Sécurité",
        "Une valeur collée dans la requête peut contenir du SQL et lire ou modifier d’autres données. "
        "Avec des paramètres, la base la traite comme du texte, jamais comme du code."),
    "weak-hash": Regle(
        "Empreinte MD5 ou SHA-1", "Sécurité",
        "Ces fonctions sont cassées : elles ne protègent ni un mot de passe ni une signature. "
        "Sans danger si l’empreinte ne sert qu’à comparer des fichiers."),
    "tls-verify-disabled": Regle(
        "Vérification TLS désactivée", "Sécurité",
        "Le programme accepte n’importe quel certificat. Quelqu’un placé sur le réseau peut lire et modifier les échanges."),
    "xss-sink": Regle(
        "HTML inséré sans échappement", "Sécurité",
        "Si le contenu vient d’un utilisateur, il peut contenir un script qui s’exécutera chez les autres visiteurs."),
    "unclosed-resource": Regle(
        "Ressource ouverte jamais fermée", "Qualité",
        "Le fichier ou la connexion reste ouvert. À force, le programme peut être incapable d’en ouvrir de nouveaux. "
        "Un bloc with ferme la ressource même en cas d’erreur."),
    "manual-close": Regle(
        "Fermeture manuelle d’une ressource", "Qualité",
        "Si une erreur survient avant close(), la ressource reste ouverte. Un bloc with la ferme dans tous les cas."),
    "mutable-default": Regle(
        "Valeur par défaut partagée entre les appels", "Qualité",
        "La liste ou le dictionnaire n’est créé qu’une fois. Ce qu’un appel y ajoute est encore là au suivant."),
    "method-cache-leak": Regle(
        "Cache qui retient les objets", "Qualité",
        "Le cache garde une référence vers chaque objet : ils ne sont jamais libérés tant que le cache est plein."),
    "unbounded-cache": Regle(
        "Cache sans limite", "Qualité",
        "Chaque argument différent ajoute une entrée. La mémoire grandit aussi longtemps que le programme tourne."),
    "global-growth": Regle(
        "Donnée globale qui grossit toujours", "Qualité",
        "Des fonctions y ajoutent des éléments et rien ne les retire. La mémoire grandit avec le temps."),
    "swallowed-exception": Regle(
        "Erreur ignorée en silence", "Qualité",
        "Quand quelque chose échoue ici, personne n’en est averti. La panne se verra plus loin, sans explication."),
    "timer-leak": Regle("setInterval sans clearInterval", "Qualité", f"Les minuteurs {_FUITE_JS}"),
    "listener-leak": Regle("Écouteur jamais retiré", "Qualité", f"Les écouteurs {_FUITE_JS}"),
    "subscription-leak": Regle("Abonnement jamais arrêté", "Qualité", f"Les abonnements {_FUITE_JS}"),
    "goroutine-ticker-leak": Regle(
        "Ticker Go jamais arrêté", "Qualité", "Sans Stop(), le ticker continue de tourner et n’est jamais libéré."),
    "scan-incomplete": Regle(
        "Fichier non analysé", "Qualité",
        "Codii n’a pas pu lire ce fichier en entier. L’absence d’alerte ne veut donc pas dire qu’il est sain."),
    "import-cycle": Regle(
        "Modules qui dépendent l’un de l’autre", "Architecture",
        "On ne peut ni comprendre, ni tester, ni déplacer un de ces modules sans les autres. "
        "Sortir la partie commune dans un module à part casse la boucle."),
    "large-file": Regle(
        "Fichier très long", "Architecture",
        "Un fichier de cette taille mélange souvent plusieurs responsabilités. "
        "Chaque modification demande d’en relire une grande partie."),
}
# Pour chaque règle : (comment Codii l'a trouvée, comment la corriger). Toujours affiché, avec ou sans LLM.
_EXPLICATIONS: dict[str, tuple[str, str]] = {
    'private-key': (
        'Codii compare chaque ligne à un motif connu : cette valeur a la forme exacte d’un début de clé privée.',
        'Créer une nouvelle valeur chez le fournisseur, révoquer l’ancienne, puis lire la nouvelle depuis une variable d’environnement ou un gestionnaire de secrets.'),
    'aws-access-key': (
        'Codii compare chaque ligne à un motif connu : cette valeur a la forme exacte d’une clé d’accès AWS.',
        'Créer une nouvelle valeur chez le fournisseur, révoquer l’ancienne, puis lire la nouvelle depuis une variable d’environnement ou un gestionnaire de secrets.'),
    'github-token': (
        'Codii compare chaque ligne à un motif connu : cette valeur a la forme exacte d’un jeton GitHub.',
        'Créer une nouvelle valeur chez le fournisseur, révoquer l’ancienne, puis lire la nouvelle depuis une variable d’environnement ou un gestionnaire de secrets.'),
    'anthropic-api-key': (
        'Codii compare chaque ligne à un motif connu : cette valeur a la forme exacte d’une clé Anthropic.',
        'Créer une nouvelle valeur chez le fournisseur, révoquer l’ancienne, puis lire la nouvelle depuis une variable d’environnement ou un gestionnaire de secrets.'),
    'openai-api-key': (
        'Codii compare chaque ligne à un motif connu : cette valeur a la forme exacte d’une clé OpenAI.',
        'Créer une nouvelle valeur chez le fournisseur, révoquer l’ancienne, puis lire la nouvelle depuis une variable d’environnement ou un gestionnaire de secrets.'),
    'slack-token': (
        'Codii compare chaque ligne à un motif connu : cette valeur a la forme exacte d’un jeton Slack.',
        'Créer une nouvelle valeur chez le fournisseur, révoquer l’ancienne, puis lire la nouvelle depuis une variable d’environnement ou un gestionnaire de secrets.'),
    'google-api-key': (
        'Codii compare chaque ligne à un motif connu : cette valeur a la forme exacte d’une clé Google.',
        'Créer une nouvelle valeur chez le fournisseur, révoquer l’ancienne, puis lire la nouvelle depuis une variable d’environnement ou un gestionnaire de secrets.'),
    'stripe-live-key': (
        'Codii compare chaque ligne à un motif connu : cette valeur a la forme exacte d’une clé Stripe de production.',
        'Créer une nouvelle valeur chez le fournisseur, révoquer l’ancienne, puis lire la nouvelle depuis une variable d’environnement ou un gestionnaire de secrets.'),
    'jwt': (
        'Codii compare chaque ligne à un motif connu : cette valeur a la forme exacte d’un jeton JWT.',
        'Créer une nouvelle valeur chez le fournisseur, révoquer l’ancienne, puis lire la nouvelle depuis une variable d’environnement ou un gestionnaire de secrets.'),
    'credentials-in-url': (
        'Codii compare chaque ligne à un motif connu : cette URL contient un utilisateur et un mot de passe avant le « @ ».',
        'Créer une nouvelle valeur chez le fournisseur, révoquer l’ancienne, puis lire la nouvelle depuis une variable d’environnement ou un gestionnaire de secrets.'),
    'hardcoded-credential': (
        'Codii cherche les variables dont le nom évoque un secret (password, token, api_key…). La valeur écrite ici est assez désordonnée pour être une vraie clé et non un exemple.',
        'Créer une nouvelle valeur chez le fournisseur, révoquer l’ancienne, puis lire la nouvelle depuis une variable d’environnement ou un gestionnaire de secrets.'),
    'token-in-localstorage': (
        'Codii compare chaque ligne à un motif connu : un appel à localStorage.setItem avec un nom qui contient token, jwt ou secret.',
        'Faire poser le jeton par le serveur dans un cookie HttpOnly, Secure et SameSite, puis retirer sa copie de localStorage.'),
    'eval-exec': (
        'Codii a repéré un appel à une fonction qui exécute du texte comme du code (eval, exec, new Function, system).',
        'Remplacer l’exécution par un traitement précis : json.loads ou ast.literal_eval pour lire des données, un dictionnaire de fonctions pour choisir une action.'),
    'unsafe-deserialization': (
        'Codii lit la structure du code Python (son arbre syntaxique), pas seulement le texte : il a trouvé un appel à pickle, marshal, shelve ou équivalent.',
        'Échanger les données en JSON. Si pickle est indispensable, ne lire que des fichiers produits par le programme et signés.'),
    'unsafe-yaml': (
        'Codii lit la structure du code Python (son arbre syntaxique), pas seulement le texte : yaml.load est appelé sans SafeLoader.',
        'Utiliser yaml.safe_load. Il lit les mêmes données sans pouvoir créer d’objets.'),
    'shell-injection': (
        'Codii a repéré une commande confiée au shell : shell=True, os.system, ou une commande JavaScript ou Java équivalente.',
        'Passer la commande sous forme de liste, par exemple subprocess.run(["git", "log", branche]), sans shell=True.'),
    'sql-injection': (
        'Codii a repéré une requête construite avec une f-string, une concaténation ou format(), au lieu de paramètres.',
        'Écrire des emplacements dans la requête (%s ou ? selon la base) et passer les valeurs à part, dans le second argument de execute.'),
    'weak-hash': (
        'Codii lit la structure du code Python (son arbre syntaxique), pas seulement le texte : hashlib.md5 ou hashlib.sha1 est appelé sans usedforsecurity=False.',
        'Mot de passe : argon2 ou bcrypt. Signature : hashlib.sha256 avec hmac. Simple comparaison de fichiers : ajouter usedforsecurity=False pour le dire clairement.'),
    'tls-verify-disabled': (
        'Codii a repéré l’option qui désactive le contrôle du certificat (verify=False ou InsecureSkipVerify).',
        'Retirer cette option. Pour un certificat interne, indiquer le fichier de l’autorité : verify="/chemin/ca.pem".'),
    'xss-sink': (
        'Codii compare chaque ligne à un motif connu : une écriture dans innerHTML, outerHTML, document.write ou dangerouslySetInnerHTML.',
        'Utiliser textContent pour du texte. Si du HTML est nécessaire, le nettoyer d’abord avec une bibliothèque comme DOMPurify.'),
    'unclosed-resource': (
        'Codii a suivi la valeur ouverte ici : aucun bloc with et aucun appel à close() dans la même fonction.',
        'Ouvrir la ressource dans un bloc with, par exemple with open(chemin) as fichier, et travailler à l’intérieur.'),
    'manual-close': (
        'Codii lit la structure du code Python (son arbre syntaxique), pas seulement le texte : la ressource est fermée par close(), mais hors d’un bloc with.',
        'Remplacer l’ouverture et le close() par un bloc with : la fermeture devient automatique.'),
    'mutable-default': (
        'Codii lit la structure du code Python (son arbre syntaxique), pas seulement le texte : un paramètre a pour valeur par défaut une liste, un dictionnaire ou un ensemble.',
        'Mettre None par défaut, puis créer la valeur au début de la fonction : if x is None: x = [].'),
    'method-cache-leak': (
        'Codii lit la structure du code Python (son arbre syntaxique), pas seulement le texte : un décorateur de cache est posé sur une méthode, donc self fait partie de la clé.',
        'Déplacer le calcul dans une fonction hors de la classe, ou utiliser functools.cached_property si le résultat dépend d’un seul objet.'),
    'unbounded-cache': (
        'Codii lit la structure du code Python (son arbre syntaxique), pas seulement le texte : le cache est déclaré sans taille maximale.',
        'Fixer une limite, par exemple @lru_cache(maxsize=1024).'),
    'global-growth': (
        'Codii lit la structure du code Python (son arbre syntaxique), pas seulement le texte : des fonctions ajoutent des éléments à cette variable globale et aucune n’en retire.',
        'Limiter la taille, retirer les éléments devenus inutiles, ou remplacer par un cache borné.'),
    'swallowed-exception': (
        'Codii lit la structure du code Python (son arbre syntaxique), pas seulement le texte : un except très large ne contient que pass.',
        'N’intercepter que l’erreur attendue, et au minimum l’écrire dans le journal avec logger.exception.'),
    'timer-leak': (
        'Codii compte les appels dans tout le fichier : il y a plus de setInterval que de clearInterval.',
        'Garder l’identifiant renvoyé par setInterval et appeler clearInterval à la fermeture, par exemple dans le retour de useEffect.'),
    'listener-leak': (
        'Codii compte les appels dans tout le fichier : il y a plus de addEventListener que de removeEventListener.',
        'Appeler removeEventListener à la fermeture avec la même fonction, ou passer un AbortController dans l’option signal.'),
    'subscription-leak': (
        'Codii compte les appels dans tout le fichier : il y a plus de subscribe que de désabonnements.',
        'Garder l’abonnement et appeler unsubscribe à la fermeture, ou utiliser takeUntil.'),
    'goroutine-ticker-leak': (
        'Codii compte les appels dans tout le fichier : il y a plus de time.NewTicker que de Stop().',
        'Ajouter defer ticker.Stop() juste après la création.'),
    'scan-incomplete': (
        'L’analyse de ce fichier s’est arrêtée avant la fin. Le détail en donne la raison.',
        'Corriger la syntaxe si elle est en cause, ou découper le fichier s’il est trop volumineux, puis relancer l’analyse.'),
    'import-cycle': (
        'Codii lit les imports de chaque fichier et suit les liens : en partant de ce module, on finit par y revenir.',
        'Déplacer ce que les deux modules partagent dans un troisième, dont ils dépendent tous les deux.'),
    'large-file': (
        'Codii compte les lignes de chaque fichier de code. Le seuil est de 800.',
        'Regrouper les fonctions par sujet et déplacer chaque groupe dans son propre fichier.'),
}
REGLES = {k: replace(r, detection=_EXPLICATIONS[k][0], solution=_EXPLICATIONS[k][1]) for k, r in REGLES.items()}
PAR_DEFAUT = Regle("Point à vérifier", "Qualité", "Le scanner a repéré un motif souvent source de problèmes.")

_PY_CREDENTIAL = re.compile(
    r"^(?P<head>\s*(?P<name>[A-Za-z_]\w*)\s*(?::\s*str\s*)?=\s*)[\"'][^\"']*[\"'](?P<tail>\s*(?:#.*)?)$"
)
_YAML_LOAD = re.compile(r"yaml\.load\(\s*([^(),]+?)\s*(?:,\s*(?:Loader\s*=\s*)?[\w.]+\s*)?\)")


def correctif_automatique(rule_id: str, langue: str | None, ligne: str) -> str | None:
    """Correctif d'une seule ligne, seulement quand il est sans ambiguïté. Sinon None : le LLM ou l'humain décide."""
    if langue != "python":
        return None
    if rule_id == "hardcoded-credential" and (m := _PY_CREDENTIAL.match(ligne)):
        return f'{m["head"]}os.environ["{m["name"].upper()}"]{m["tail"]}'
    if rule_id == "unsafe-yaml":
        fixed = _YAML_LOAD.sub(r"yaml.safe_load(\1)", ligne)
        return fixed if fixed != ligne else None
    if rule_id == "tls-verify-disabled":
        fixed = re.sub(r",\s*verify\s*=\s*False", "", ligne)
        return fixed if fixed != ligne else None
    return None
