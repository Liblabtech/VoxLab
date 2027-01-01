import shlex
from pathlib import Path, PureWindowsPath
from typing import Any


class SafetyError(ValueError):
    pass


SENSITIVE_NAMES = {
    ".env",
    ".npmrc",
    ".pypirc",
    "credentials",
    "credentials.json",
    "id_dsa",
    "id_ecdsa",
    "id_ed25519",
    "id_rsa",
    ".gitconfig",
}
SENSITIVE_SUFFIXES = {".pem", ".key", ".p12", ".pfx"}
SENSITIVE_KEY_PARTS = (
    "authorization",
    "api_key",
    "apikey",
    "cookie",
    "credential",
    "password",
    "secret",
    "token",
)
EXACT_COMMANDS = {
    ("git", "status"),
    ("git", "status", "--short"),
    ("git", "diff"),
    ("git", "diff", "--stat"),
    ("git", "log", "-1"),
    ("git", "show", "--stat"),
    ("git", "--version"),
    ("python", "--version"),
}
TEST_PREFIXES = (
    ("python", "-m", "pytest"),
    ("pytest",),
    ("python", "-m", "unittest"),
    ("python", "-m", "compileall"),
)


def is_protected_name(name: str) -> bool:
    lowered = name.lower()
    return (
        lowered == ".git"
        or lowered in SENSITIVE_NAMES
        or lowered.endswith(tuple(SENSITIVE_SUFFIXES))
    )


def sanitize(value: Any) -> Any:
    if isinstance(value, dict):
        cleaned: dict[str, Any] = {}
        for key, item in value.items():
            lowered = str(key).lower()
            if any(part in lowered for part in SENSITIVE_KEY_PARTS):
                cleaned[str(key)] = "***"
            else:
                cleaned[str(key)] = sanitize(item)
        return cleaned
    if isinstance(value, (list, tuple)):
        return [sanitize(item) for item in value]
    if isinstance(value, str):
        return value[:4000] + "…" if len(value) > 4000 else value
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return str(value)


def _is_rooted(path: Path) -> bool:
    return bool(path.anchor or PureWindowsPath(str(path)).anchor)


class RelativePathPolicy:
    def __init__(self, root: Path) -> None:
        self.root = root.expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def resolve(self, relative: str) -> Path:
        if not relative or "\x00" in relative:
            raise SafetyError("Chemin vide ou invalide")
        candidate = Path(relative)
        if _is_rooted(candidate) or ".." in candidate.parts:
            raise SafetyError("Le chemin doit rester relatif au dossier autorisé")
        lowered_parts = {part.lower() for part in candidate.parts}
        if ".git" in lowered_parts or lowered_parts & SENSITIVE_NAMES:
            raise SafetyError("Ce type de fichier est protégé")
        if any(part.lower().endswith(tuple(SENSITIVE_SUFFIXES)) for part in candidate.parts):
            raise SafetyError("Ce type de fichier est protégé")
        resolved = (self.root / candidate).resolve(strict=False)
        try:
            resolved.relative_to(self.root)
        except ValueError as exc:
            raise SafetyError("Le chemin sort du dossier autorisé") from exc
        current = self.root / candidate
        while current != self.root and self.root in current.parents:
            if current.is_symlink():
                raise SafetyError("Les liens symboliques sont refusés")
            current = current.parent
        return resolved


def _argument_path(part: str) -> Path:
    return Path(part.split("=", 1)[-1])


def validated_command(command: str) -> list[str]:
    if "\\" in command:
        raise SafetyError("Utilisez des chemins avec des barres obliques / dans les commandes")
    try:
        parts = shlex.split(command)
    except ValueError as exc:
        raise SafetyError("Commande invalide") from exc
    if not parts:
        raise SafetyError("Commande vide")
    if any(
        "\x00" in part
        or ".." in _argument_path(part).parts
        or _is_rooted(_argument_path(part))
        or ".git" in part.lower()
        or _argument_path(part).name.lower() in SENSITIVE_NAMES
        for part in parts
    ):
        raise SafetyError("Commande invalide")
    if any(part.lower().endswith(tuple(SENSITIVE_SUFFIXES)) for part in parts):
        raise SafetyError("Commande refusée")
    tuple_parts = tuple(parts)
    if tuple_parts in EXACT_COMMANDS:
        return parts
    if any(tuple_parts[: len(prefix)] == prefix for prefix in TEST_PREFIXES):
        return parts
    raise SafetyError("Cette commande n’est pas dans l’allowlist du prototype")
