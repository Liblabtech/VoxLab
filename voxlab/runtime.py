import os
import subprocess
import tempfile
from pathlib import Path

from .agents.manager import AgentRunner, SdkAgentRunner, SimulatedAgentRunner
from .approvals import ApprovalCenter
from .config import Settings
from .controllers import (
    DockerRepoController,
    SimulatedPCController,
    SimulatedRepoController,
    WindowsPCController,
)
from .events import EventLog
from .voice import SimulatedVoiceService, VoiceService
from .voice_real import RealVoiceService


class VoxLabRuntime:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.settings.validate_real_mode()
        api_key = os.getenv("MISTRAL_API_KEY") if settings.mode == "real" else None
        if settings.mode == "real" and not api_key:
            raise RuntimeError("MISTRAL_API_KEY est requise pour le mode réel")
        if settings.mode == "real" and not settings.repo_path.is_dir():
            raise RuntimeError("Le dépôt Windows configuré est introuvable")
        self.events = EventLog(settings.database_path)
        self.approvals = ApprovalCenter(self.events)
        self._temporary_directories: list[tempfile.TemporaryDirectory[str]] = []
        self._controllers: list[object] = []
        self._closed = False
        if settings.mode == "simulated":
            repo_path = self._temporary_directory("repo")
            playground_path = self._temporary_directory("pc")
            subprocess.run(["git", "init"], cwd=repo_path, capture_output=True, check=True)
            (repo_path / "README.md").write_text("Dépôt simulé VoxLab\n", encoding="utf-8")
            (playground_path / "bienvenue.txt").write_text(
                "Dossier PC simulé VoxLab\n",
                encoding="utf-8",
            )
            repo_controller = SimulatedRepoController(repo_path)
            pc_controller = SimulatedPCController(playground_path)
            self._runner: AgentRunner = SimulatedAgentRunner(
                repo_controller=repo_controller,
                pc_controller=pc_controller,
                events=self.events,
                approvals=self.approvals,
            )
            self._voice: VoiceService = SimulatedVoiceService(
                runner=self._runner,
                events=self.events,
            )
        else:
            assert api_key is not None
            repo_controller = DockerRepoController(settings.repo_path)
            pc_controller = WindowsPCController(settings.playground_path)
            self._runner = SdkAgentRunner(
                model=settings.model,
                repo_controller=repo_controller,
                pc_controller=pc_controller,
                events=self.events,
                approvals=self.approvals,
            )
            self._voice = RealVoiceService(
                api_key=api_key,
                runner=self._runner,
                events=self.events,
            )
        self._controllers.extend([repo_controller, pc_controller])

    def _temporary_directory(self, name: str) -> Path:
        directory = tempfile.TemporaryDirectory(prefix=f"voxlab-{name}-")
        self._temporary_directories.append(directory)
        return Path(directory.name)

    @property
    def mode(self) -> str:
        return self.settings.mode

    @property
    def running(self) -> bool:
        return self._voice.running

    async def start_voice(self) -> None:
        await self._voice.start()

    async def stop_voice(self) -> None:
        await self._voice.stop()

    async def send_text(self, text: str) -> str:
        return await self._voice.send_text(text)

    async def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            await self.stop_voice()
        finally:
            try:
                for controller in self._controllers:
                    close = getattr(controller, "close", None)
                    if close is not None:
                        close()
            finally:
                self.events.close()
                for directory in self._temporary_directories:
                    directory.cleanup()
