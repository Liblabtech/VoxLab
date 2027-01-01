import subprocess
import uuid
from pathlib import Path

from ..security import (
    SENSITIVE_NAMES,
    SENSITIVE_SUFFIXES,
    RelativePathPolicy,
    SafetyError,
    validated_command,
)
from .simulated import MAX_OUTPUT_CHARS, MAX_TEXT_CHARS


class DockerRepoController:
    def __init__(self, repo_path: Path) -> None:
        self._policy = RelativePathPolicy(repo_path)
        self._root = self._policy.root
        self._name = f"voxlab-repo-{uuid.uuid4().hex}"
        self._started = False
        if any(character in str(self._root) for character in [",", "\n", "\r"]):
            raise SafetyError("Le chemin du dépôt contient un caractère non pris en charge")

    def _docker(self, arguments: list[str], timeout: int = 60) -> str:
        try:
            result = subprocess.run(
                ["docker", *arguments],
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise SafetyError("Docker a dépassé le délai autorisé") from exc
        output = (result.stdout + result.stderr)[-MAX_OUTPUT_CHARS:]
        if result.returncode != 0:
            raise SafetyError(f"Erreur Docker : {output}")
        return output

    def _start(self) -> None:
        if self._started:
            return
        arguments = [
            "run",
            "-d",
            "--name",
            self._name,
            "--network",
            "none",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "--pids-limit",
            "128",
            "--memory",
            "512m",
            "--cpus",
            "1",
            "--user",
            "1000:1000",
            "--mount",
            f"type=bind,source={self._root},target=/workspace/repo",
            "--workdir",
            "/workspace/repo",
        ]
        git_path = self._root / ".git"
        if git_path.exists():
            arguments.extend(
                [
                    "--mount",
                    f"type=bind,source={git_path},target=/workspace/repo/.git,readonly",
                ]
            )
        arguments.extend(
            [
                "python:3.12-bookworm",
                "sh",
                "-c",
                "while true; do sleep 3600; done",
            ]
        )
        self._docker(arguments, timeout=120)
        self._started = True

    def _relative(self, relative: str) -> str:
        resolved = self._policy.resolve(relative)
        return resolved.relative_to(self._root).as_posix() or "."

    def _exec(self, arguments: list[str], timeout: int = 60) -> str:
        self._start()
        return self._docker(
            ["exec", "--workdir", "/workspace/repo", "--user", "1000:1000", self._name, *arguments],
            timeout=timeout,
        )

    def list_files(self, relative: str) -> list[str]:
        import json

        normalized = self._relative(relative)
        protected = {".git", *SENSITIVE_NAMES}
        suffixes = tuple(SENSITIVE_SUFFIXES)
        script = (
            "import json,pathlib,sys; "
            "root=pathlib.Path('/workspace/repo'); "
            "path=root/sys.argv[1]; "
            "items=[path] if path.is_file() else sorted(path.iterdir()); "
            f"protected={protected!r}; "
            f"suffixes={suffixes!r}; "
            "items=[item for item in items if item.name.lower() not in protected "
            "and not item.name.lower().endswith(suffixes)]; "
            "print(json.dumps([str(item.relative_to(root)) for item in items[:200]]))"
        )
        output = self._exec(["python", "-c", script, normalized])
        return json.loads(output.strip().splitlines()[-1])

    def read_file(self, relative: str) -> str:
        normalized = self._relative(relative)
        script = (
            "import pathlib,sys; "
            "path=pathlib.Path('/workspace/repo')/sys.argv[1]; "
            "data=path.read_bytes(); "
            f"assert len(data) <= {MAX_TEXT_CHARS}, 'Fichier trop volumineux'; "
            "sys.stdout.buffer.write(data)"
        )
        return self._exec(["python", "-c", script, normalized])

    def write_file(self, relative: str, content: str) -> str:
        if len(content) > MAX_TEXT_CHARS:
            raise SafetyError("Contenu trop volumineux pour le prototype")
        normalized = self._relative(relative)
        script = (
            "import pathlib,sys; "
            "path=pathlib.Path('/workspace/repo')/sys.argv[1]; "
            "path.parent.mkdir(parents=True,exist_ok=True); "
            "path.write_text(sys.argv[2],encoding='utf-8')"
        )
        self._exec(["python", "-c", script, normalized, content])
        return normalized

    def run_command(self, command: str) -> str:
        parts = validated_command(command)
        output = self._exec(parts)
        return output or "Commande terminée sans sortie"

    def close(self) -> None:
        if not self._started:
            return
        subprocess.run(
            ["docker", "rm", "-f", self._name],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        self._started = False
