import os
import subprocess
from pathlib import Path

from ..security import RelativePathPolicy, SafetyError, is_protected_name, validated_command

MAX_TEXT_CHARS = 16_000
MAX_OUTPUT_CHARS = 20_000


class LocalFileOperations:
    def __init__(self, root: Path) -> None:
        self._policy = RelativePathPolicy(root)

    def list_files(self, relative: str) -> list[str]:
        path = self._policy.resolve(relative)
        if not path.exists():
            raise SafetyError("Ce chemin n’existe pas")
        if path.is_file():
            return [path.name]
        return [
            item.relative_to(self._policy.root).as_posix()
            for item in sorted(path.iterdir())
            if not is_protected_name(item.name)
        ][:200]

    def read_file(self, relative: str) -> str:
        path = self._policy.resolve(relative)
        if not path.is_file():
            raise SafetyError("Ce chemin n’est pas un fichier")
        if path.stat().st_size > MAX_TEXT_CHARS:
            raise SafetyError("Fichier trop volumineux pour le prototype")
        try:
            return path.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise SafetyError("Seuls les fichiers texte UTF-8 sont acceptés") from exc

    def write_file(self, relative: str, content: str) -> str:
        if len(content) > MAX_TEXT_CHARS:
            raise SafetyError("Contenu trop volumineux pour le prototype")
        path = self._policy.resolve(relative)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path.relative_to(self._policy.root).as_posix()


class SimulatedRepoController(LocalFileOperations):
    def __init__(self, root: Path) -> None:
        super().__init__(root)
        self._root = self._policy.root

    def run_command(self, command: str) -> str:
        parts = validated_command(command)
        environment = {
            "PATH": os.environ.get("PATH", ""),
            "HOME": str(self._root),
            "PYTHONPATH": "",
        }
        try:
            result = subprocess.run(
                parts,
                cwd=self._root,
                env=environment,
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise SafetyError("La commande a dépassé 60 secondes") from exc
        output = (result.stdout + result.stderr)[-MAX_OUTPUT_CHARS:]
        if result.returncode != 0:
            raise SafetyError(f"Commande en échec ({result.returncode}) : {output}")
        return output or "Commande terminée sans sortie"

    def close(self) -> None:
        return None


class SimulatedPCController(LocalFileOperations):
    def system_info(self) -> dict[str, str]:
        return {"mode": "simulation", "système": "Windows simulé"}

    def launch_app(self, app: str) -> str:
        normalized = app.strip().lower()
        if normalized not in {"bloc-notes", "calculatrice", "notepad", "calc"}:
            raise SafetyError("Cette application n’est pas autorisée")
        return f"Ouverture simulée de {normalized}"

    def close(self) -> None:
        return None
