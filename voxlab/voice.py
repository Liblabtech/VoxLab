import unicodedata
from typing import Protocol

from .agents.manager import AgentRunner
from .events import EventLog


class VoiceService(Protocol):
    @property
    def running(self) -> bool: ...

    async def start(self) -> None: ...

    async def stop(self) -> None: ...

    async def send_text(self, text: str) -> str: ...


def normalized(text: str) -> str:
    return "".join(
        character
        for character in unicodedata.normalize("NFKD", text.lower())
        if not unicodedata.combining(character)
    )


class SimulatedVoiceService:
    def __init__(self, *, runner: AgentRunner, events: EventLog) -> None:
        self._runner = runner
        self._events = events
        self._running = False

    @property
    def running(self) -> bool:
        return self._running

    async def start(self) -> None:
        if self._running:
            raise RuntimeError("La session vocale simulée est déjà active")
        self._running = True
        self._events.emit("mode", "Mode simulation : aucune action réelle")
        self._events.emit(
            "message",
            "Simulation prête. Écrivez une demande commençant par « dépôt » ou « PC ».",
            agent="voix",
        )

    async def stop(self) -> None:
        await self._runner.cancel_all()
        self._running = False
        self._events.emit("mode", "Session simulée arrêtée")

    async def send_text(self, text: str) -> str:
        if not self._running:
            raise RuntimeError("Démarrez d’abord la session simulée")
        cleaned = text.strip()
        if not cleaned:
            raise ValueError("Message vide")
        self._events.emit("transcript", cleaned, agent="vous")
        route = normalized(cleaned)
        if any(word in route for word in ["depot", "git", "code", "test", "readme"]):
            answer = await self._runner.run_repo_task(cleaned)
        elif any(
            word in route
            for word in ["pc", "ordinateur", "systeme", "application", "ouvre", "playground"]
        ):
            answer = await self._runner.run_pc_task(cleaned)
        else:
            answer = (
                "Je peux transmettre une demande à l’agent dépôt ou à l’agent PC. "
                "Commencez par « dépôt » ou « PC »."
            )
        self._events.emit("message", answer, agent="voix")
        return answer
