"""Clonage isolé d'un dépôt GitHub public. Aucun code du dépôt n'est exécuté."""
from __future__ import annotations

import os
import re
import shutil
import stat
import subprocess
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from code_assistant.errors import RepositoryError

_URL = re.compile(
    r"(?:https?://)?(?:www\.)?github\.com/"
    r"(?P<owner>[A-Za-z0-9](?:[A-Za-z0-9-]{0,38}))/(?P<name>[A-Za-z0-9._-]{1,100}?)(?:\.git)?/?",
    re.IGNORECASE,
)
# Variables transmises à git : ni clé API ni jeton de l'environnement du serveur.
_ENV_KEPT = {"PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "TEMP", "TMP", "TMPDIR",
             "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "SSL_CERT_FILE", "GIT_SSL_CAINFO"}
POLL_S = 0.2


@dataclass(frozen=True)
class RepoRef:
    owner: str
    name: str

    @property
    def url(self) -> str:
        return f"https://github.com/{self.owner}/{self.name}.git"


def parse_url(raw: str) -> RepoRef:
    match = _URL.fullmatch(raw.strip())
    if not match or match["name"] in {".", ".."}:
        raise RepositoryError(
            "Cette adresse n’est pas celle d’un dépôt GitHub. Format attendu : github.com/proprietaire/depot."
        )
    return RepoRef(match["owner"], match["name"])


def remove_tree(path: Path) -> None:
    """Windows : les fichiers de .git sont en lecture seule, il faut lever l'attribut avant de supprimer."""
    def retry(function, target, _exc):
        try:
            os.chmod(target, stat.S_IWRITE)
            function(target)
        except OSError:
            pass
    if path.exists():
        shutil.rmtree(path, onerror=retry)


def _size(path: Path) -> int:
    total = 0
    for folder, _, files in os.walk(path):
        for name in files:
            try:
                total += os.lstat(os.path.join(folder, name)).st_size
            except OSError:  # fichier temporaire de git déjà renommé
                continue
    return total


def _git_env(home: Path) -> dict[str, str]:
    """Environnement sans aucun identifiant du poste : jamais d'accès à un dépôt privé du serveur."""
    env = {k: v for k, v in os.environ.items() if k.upper() in _ENV_KEPT}
    env.update(
        GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never", GIT_ASKPASS="", GIT_LFS_SKIP_SMUDGE="1",
        # HOME vide : ni ~/.netrc ni configuration personnelle.
        HOME=str(home), USERPROFILE=str(home), GIT_CONFIG_GLOBAL=os.devnull, LC_ALL="C",
    )
    if os.name != "nt":  # sous Windows, la configuration système contient les certificats TLS de git
        env["GIT_CONFIG_NOSYSTEM"] = "1"
    return env


def clone(ref: RepoRef, dest: Path, max_bytes: int, timeout_s: int, check: Callable[[], None] = lambda: None) -> str:
    """Clone la dernière version dans `dest`, sans historique ni .git. Retourne le commit court.

    `check` est appelé régulièrement et peut lever une exception pour interrompre le clonage.
    """
    command = [
        "git", "-c", "credential.helper=", "-c", "core.symlinks=false", "-c", f"core.hooksPath={os.devnull}",
        "-c", "core.longpaths=true", "-c", "core.autocrlf=false",
        "-c", "protocol.allow=never", "-c", "protocol.https.allow=always",
        "clone", "--quiet", "--depth=1", "--single-branch", "--no-tags", "--no-recurse-submodules",
        "--", ref.url, str(dest),
    ]
    deadline = time.monotonic() + timeout_s
    # Un fichier plutôt qu'un tube : rien à vider pendant l'attente.
    with tempfile.TemporaryFile() as errors:
        try:
            process = subprocess.Popen(  # nosec : toujours attendu ou tué dans le finally ci-dessous
                command, env=_git_env(dest.parent),
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=errors)
        except OSError as exc:
            raise RepositoryError("Git n’est pas installé sur le serveur.") from exc
        try:
            while process.poll() is None:
                check()
                if time.monotonic() > deadline:
                    raise RepositoryError(f"Le clonage dépasse {timeout_s} secondes. Essayez un dépôt plus petit.")
                if _size(dest) > max_bytes:
                    raise _too_big(max_bytes)
                time.sleep(POLL_S)
        finally:
            if process.poll() is None:
                process.kill()
            process.wait()
        errors.seek(0)
        message = errors.read().decode("utf-8", "replace")

    if process.returncode != 0:
        if re.search(r"not found|could not read Username|Authentication failed|terminal prompts disabled", message):
            raise RepositoryError("Dépôt privé ou introuvable. Vérifiez l’URL ou choisissez un dépôt public.")
        raise RepositoryError("GitHub ne répond pas. Relancez l’analyse dans quelques minutes.")

    result = subprocess.run(["git", "-C", str(dest), "rev-parse", "--short=7", "HEAD"], env=_git_env(dest.parent),
                            capture_output=True, text=True, timeout=30)
    if result.returncode != 0:
        raise RepositoryError("Ce dépôt est vide.")
    remove_tree(dest / ".git")
    if _size(dest) > max_bytes:
        raise _too_big(max_bytes)
    return result.stdout.strip()


def _too_big(max_bytes: int) -> RepositoryError:
    return RepositoryError(f"Ce dépôt dépasse la limite de {max_bytes // 1_000_000} Mo.")
