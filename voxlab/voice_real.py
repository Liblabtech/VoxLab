import asyncio
from typing import Any

from mistralai.client import Mistral
from mistralai.extra.voice_agents import DefaultAudioInterface, function_tool

from .agents.manager import AgentRunner
from .events import EventLog
from .security import sanitize

FRENCH_INSTRUCTIONS = (
    "Tu es VoxLab, un orchestrateur vocal en français. Tu réponds brièvement en français. "
    "Pour toute action sur un dépôt, utilise deleguer_au_depot. Pour toute action sur le PC, "
    "utilise deleguer_au_pc. Annonce l’agent choisi et l’action avant de déléguer. Ne prétends "
    "jamais qu’une action est approuvée ou terminée sans le résultat de l’outil. Ne demande "
    "jamais de secrets, de shell PC, de droits administrateur, de souris ou de clavier."
)


def build_voice_tools(runner: AgentRunner) -> list[Any]:
    @function_tool(
        name="deleguer_au_depot",
        description="Délègue une tâche de lecture, modification ou test à l’agent du dépôt local.",
        filler={"text": "Je transmets la demande à l’agent dépôt."},
        timeout_ms=300_000,
    )
    async def deleguer_au_depot(task: str) -> str:
        return await runner.run_repo_task(task)

    @function_tool(
        name="deleguer_au_pc",
        description="Délègue une action autorisée sur les fichiers ou applications du PC Windows.",
        filler={"text": "Je transmets la demande à l’agent PC."},
        timeout_ms=300_000,
    )
    async def deleguer_au_pc(task: str) -> str:
        return await runner.run_pc_task(task)

    return [deleguer_au_depot, deleguer_au_pc]


class RealVoiceService:
    def __init__(self, *, api_key: str, runner: AgentRunner, events: EventLog) -> None:
        self._api_key = api_key
        self._runner = runner
        self._events = events
        self._session: Any = None
        self._wait_task: asyncio.Task[None] | None = None

    @property
    def running(self) -> bool:
        return self._session is not None and (self._wait_task is None or not self._wait_task.done())

    async def start(self) -> None:
        if self.running:
            raise RuntimeError("La session vocale réelle est déjà active")
        client = Mistral(api_key=self._api_key)
        session = await client.audio.sessions.init(
            llm={"model": "mistral-small-latest"},
            stt={"language": "fr"},
            tts={"voice_id": "fr_marie_neutral"},
            turn={"allow_interruptions": True},
            instructions=FRENCH_INSTRUCTIONS,
            tools=build_voice_tools(self._runner),
            audio_interface=DefaultAudioInterface(),
            welcome_message=(
                "VoxLab est prêt. Quelle action voulez-vous confier au dépôt ou au PC ?"
            ),
        )
        self._session = session
        session.on("transcript", self._on_transcript)
        session.on("tool_call_started", self._on_tool_event)
        session.on("tool_call_ended", self._on_tool_event)
        session.on("agent_state_changed", self._on_state)
        session.on("error", self._on_error)
        session.on("disconnected", self._on_disconnected)
        try:
            await session.connect()
        except Exception:
            await session.close()
            self._session = None
            raise
        self._wait_task = asyncio.create_task(session.wait())
        self._events.emit("mode", "Mode réel vocal activé")

    async def stop(self) -> None:
        session = self._session
        self._session = None
        try:
            if session is not None:
                await session.close()
            if self._wait_task is not None:
                await self._wait_task
        finally:
            self._wait_task = None
            await self._runner.cancel_all()
            self._events.emit("mode", "Session vocale réelle arrêtée")

    async def send_text(self, text: str) -> str:
        raise RuntimeError("La saisie texte est disponible uniquement en mode simulation")

    def _on_transcript(self, event: Any) -> None:
        if not event.final:
            return
        agent = "vous" if event.role == "user" else "voix"
        self._events.emit(
            "transcript",
            event.content,
            agent=agent,
            data={"role": event.role, "event_id": event.id},
        )

    def _on_tool_event(self, event: Any) -> None:
        self._events.emit(
            "tool",
            "Événement d’outil vocal",
            agent="voix",
            data=sanitize(event.model_dump(mode="json")),
        )

    def _on_state(self, event: Any) -> None:
        self._events.emit(
            "voice_state",
            str(getattr(event, "state", "état inconnu")),
            agent="voix",
        )

    def _on_error(self, event: Any) -> None:
        self._events.emit(
            "error",
            str(getattr(event, "message", "Erreur vocale")),
            agent="voix",
            data=sanitize(event.model_dump(mode="json")),
        )

    def _on_disconnected(self, event: Any) -> None:
        self._events.emit(
            "mode",
            "Session vocale déconnectée",
            agent="voix",
            data={"session_id": getattr(event, "session_id", None)},
        )
