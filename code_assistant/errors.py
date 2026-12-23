class CodeAssistantError(Exception):
    """Erreur de base du projet."""


class ConfigError(CodeAssistantError):
    """Configuration invalide ou dépendance manquante."""


class IngestionError(CodeAssistantError):
    """Échec de lecture, découpage ou indexation du dépôt."""


class LLMError(CodeAssistantError):
    """Échec d'appel au modèle (réseau, quota, refus, réponse vide)."""


class EvaluationError(CodeAssistantError):
    """Jeu d'évaluation invalide ou échec de l'évaluation."""


class RepositoryError(CodeAssistantError):
    """Dépôt distant refusé : URL invalide, privé, introuvable ou trop volumineux. Message affichable tel quel."""


class Cancelled(CodeAssistantError):
    """Analyse annulée par l'utilisateur."""
