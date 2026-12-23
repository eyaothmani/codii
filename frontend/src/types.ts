export type Severite = 'Critique' | 'Élevé' | 'Moyen' | 'Faible'

export type Lignes = { debut: number; fin: number }

export type Source = Lignes & { fichier: string; note: string }

export type Alerte = Lignes & {
  id: string
  severite: Severite
  categorie: 'Architecture' | 'Sécurité' | 'Qualité'
  titre: string
  fichier: string
  risque: string
  /** Ce que le scanner a vu à cet endroit précis. */
  detail?: string
  /** Comment Codii a trouvé le problème. */
  detection?: string
  /** Comment le corriger, en mots. Toujours présent. */
  solution?: string
  /** Remplace exactement les lignes debut à fin. Absent : personne ne l'a encore écrit. */
  correctif?: string | null
}

export type Module = {
  id: string
  role: string
  /** Colonne 0 à 2, rangée à partir de 0 sur la carte. */
  colonne: number
  rangee: number
  fichiers: string[]
  depend: string[]
}

export type Question = {
  question: string
  mots: string[]
  reponse: string
  sources: Source[]
}

type Base = {
  id: string
  proprietaire: string
  nom: string
  description: string
  commit: string
  note: number
  verdict: string
  resume: string
  scores: Record<string, number>
  /** De la plus grave à la moins grave. */
  alertes: Alerte[]
  modules: Module[]
}

/** Dépôt fictif livré avec l'interface : fonctionne sans serveur. */
export type Depot = Base & {
  fichiers: { chemin: string; contenu: string }[]
  questions: Question[]
}

/** Ce que les écrans affichent, que le dépôt vienne du serveur ou des exemples. */
export type Rapport = Base & {
  chemins: string[]
  suggestions: string[]
  nombreAlertes: number
  exemple: boolean
}

export type Resume = {
  id: string
  nom: string
  description: string
  note: number
  nombre: number
  pire: Severite | null
}

export type Echange = {
  id: number
  question: string
  statut: 'recherche' | 'ecriture' | 'ok' | 'sans-preuve' | 'erreur'
  reponse?: string
  sources?: Source[]
}

export type Evenement =
  | { type: 'etape'; etape: string; total: number }
  | { type: 'journal'; etape: string; texte: string; fichier?: string }
  | { type: 'carte'; modules: Module[] }
  | { type: 'alerte'; alerte: Alerte }
  | { type: 'fin'; depot: string }
  | { type: 'echec'; message: string }
  | { type: 'annulee' }

export type Verdict = 'respecte' | 'partiel' | 'non' | 'inverifiable'

export type Critere = {
  titre: string
  detail: string
  /** Absent tant que la vérification est en cours. */
  verdict?: Verdict
  explication?: string
  amelioration?: string
  sources?: Source[]
}
