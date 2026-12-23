import type { Alerte, Critere, Evenement, Lignes, Rapport, Resume, Source } from './types'

export class ErreurApi extends Error {
  constructor(
    message: string,
    readonly statut: number
  ) {
    super(message)
  }
}

const INJOIGNABLE = 'Le serveur Codii ne répond pas. Vérifiez qu’il est lancé, puis réessayez.'

async function appeler(chemin: string, options?: RequestInit): Promise<Response> {
  let reponse: Response
  try {
    reponse = await fetch(`/web${chemin}`, options)
  } catch (erreur) {
    if (erreur instanceof DOMException && erreur.name === 'AbortError') throw erreur
    throw new ErreurApi(INJOIGNABLE, 0)
  }
  if (reponse.ok) return reponse
  const corps = await reponse.json().catch(() => null)
  // Le proxy de développement répond 500 sans corps quand l'API est éteinte.
  const message = typeof corps?.detail === 'string' ? corps.detail : reponse.status >= 500 ? INJOIGNABLE : 'Demande refusée.'
  throw new ErreurApi(message, reponse.status)
}

const json = (corps: unknown): RequestInit => ({
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(corps),
})

const id = encodeURIComponent

export async function lireEtat(): Promise<{ llm: boolean }> {
  return (await appeler('/etat')).json()
}

export async function lancerAnalyse(url: string): Promise<{ id: string }> {
  return (await appeler('/analyses', json({ url }))).json()
}

export async function suivreAnalyse(
  analyse: string,
  depuis: number,
  signal: AbortSignal
): Promise<{ nom: string; evenements: Evenement[]; suivant: number }> {
  return (await appeler(`/analyses/${id(analyse)}?depuis=${depuis}`, { signal })).json()
}

export async function annulerAnalyse(analyse: string) {
  await appeler(`/analyses/${id(analyse)}`, { method: 'DELETE' })
}

export async function listerDepots(): Promise<Resume[]> {
  return (await appeler('/depots')).json()
}

export async function lireDepot(depot: string): Promise<Rapport> {
  const r = await (await appeler(`/depots/${id(depot)}`)).json()
  return { ...r, nombreAlertes: r.nombre_alertes, exemple: false, suggestions: suggerer(r) }
}

export async function lireFichier(depot: string, chemin: string): Promise<string> {
  return (await (await appeler(`/depots/${id(depot)}/fichier?chemin=${id(chemin)}`)).json()).contenu
}

export type Correctif = (Lignes & { correctif: string }) | { impossible: string }

export async function demanderCorrectif(depot: string, alerte: Alerte): Promise<Correctif> {
  return (await appeler(`/depots/${id(depot)}/alertes/${id(alerte.id)}/correctif`, { method: 'POST' })).json()
}

type Fin = { statut: 'ok' | 'sans-preuve' | 'erreur'; reponse?: string; sources?: Source[] }

/** Lit la réponse au fil de l'eau : une ligne JSON par événement. */
export async function poserQuestion(
  depot: string,
  question: string,
  onTexte: (texte: string) => void,
  signal: AbortSignal
): Promise<Fin> {
  const reponse = await appeler(`/depots/${id(depot)}/questions`, { ...json({ question }), signal })
  let texte = ''
  for await (const evenement of lignesJson(reponse)) {
    if (evenement.type === 'fin') return evenement
    texte += evenement.delta
    onTexte(texte)
  }
  return { statut: 'erreur' }
}

function suggerer(r: Rapport): string[] {
  const central = [...r.modules].sort((a, b) => utilisePar(r, b.id) - utilisePar(r, a.id))[0]
  const entree = r.modules.find((m) => m.rangee === 0 && m.depend.length > 0)
  return [
    entree ? `Que fait le module ${entree.id} ?` : 'Comment le programme démarre-t-il ?',
    central && central.id !== entree?.id ? `À quoi sert ${central.id} ?` : 'Quelles sont les fonctions principales ?',
    'Comment les erreurs sont-elles gérées ?',
    'Où est lue la configuration ?',
  ]
}

const utilisePar = (r: Rapport, module: string) => r.modules.filter((m) => m.depend.includes(module)).length

/** Vérifie un document. `onCriteres` reçoit la liste, puis la liste mise à jour à chaque verdict. */
export async function verifierCriteres(
  depot: string,
  document: Blob,
  onCriteres: (criteres: Critere[]) => void,
  signal: AbortSignal
): Promise<string> {
  const reponse = await appeler(`/depots/${id(depot)}/criteres`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/octet-stream' },
    body: document,
    signal,
  })
  let criteres: Critere[] = []
  for await (const evenement of lignesJson(reponse)) {
    if (evenement.type === 'fin') return evenement.message
    if (evenement.type === 'criteres') criteres = evenement.criteres
    else {
      const { type: _, rang, ...verdict } = evenement
      criteres = criteres.map((c, i) => (i === rang ? { ...c, ...verdict } : c))
    }
    onCriteres(criteres)
  }
  return 'La vérification s’est interrompue. Réessayez.'
}

async function* lignesJson(reponse: Response): AsyncGenerator<any> {
  const lecteur = reponse.body!.pipeThrough(new TextDecoderStream()).getReader()
  let tampon = ''
  for (;;) {
    const { done, value } = await lecteur.read()
    tampon += value ?? ''
    const lignes = tampon.split('\n')
    tampon = lignes.pop()!
    for (const ligne of lignes) yield JSON.parse(ligne)
    if (done) return
  }
}
