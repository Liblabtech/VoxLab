import os
import platform
import subprocess
from pathlib import Path

from ..security import SafetyError
from .simulated import LocalFileOperations


class WindowsPCController(LocalFileOperations):
    def __init__(self, playground_path: Path) -> None:
        if os.name != "nt":
            raise RuntimeError("L’adaptateur PC réel nécessite Windows")
        super().__init__(playground_path)
        windows_root = Path(os.environ.get("WINDIR", r"C:\Windows"))
        self._apps = {
            "bloc-notes": windows_root / "System32" / "notepad.exe",
            "notepad": windows_root / "System32" / "notepad.exe",
            "calculatrice": windows_root / "System32" / "calc.exe",
            "calc": windows_root / "System32" / "calc.exe",
        }

    def system_info(self) -> dict[str, str]:
        return {
            "système": platform.system(),
            "version": platform.release(),
            "architecture": platform.machine(),
        }

    def launch_app(self, app: str) -> str:
        normalized = app.strip().lower()
        try:
            executable = self._apps[normalized]
        except KeyError as exc:
            raise SafetyError("Cette application n’est pas autorisée") from exc
        resolved = executable.resolve()
        if resolved != executable.absolute() or not resolved.is_file():
            raise SafetyError("L’application autorisée est introuvable")
        subprocess.Popen([str(resolved)], close_fds=True)
        return f"Application ouverte : {normalized}"

    def close(self) -> None:
        return None
