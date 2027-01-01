import uuid
from functools import partial
from typing import Any, Protocol

from mistralai import agents

from ..approvals import ApprovalCenter
from ..controllers.base import PCController, RepoController
from ..events import EventLog
from ..security import sanitize
from .common import (
    PCSessionInput,
    RepoSessionInput,
    pc_controllers,
    repo_controllers,
)
from .pc import build_pc_agent
from .repo import build_repo_agent


class AgentRunner(Protocol):
    async def run_repo_task(self, task: str) -> str: ...

    async def run_pc_task(self, task: str) -> str: ...

    async def cancel_all(self) -> None: ...


class SdkAgentRunner:
    def __init__(
        self,
        *,
        model: str,
        repo_controller: RepoController,
        pc_controller: PCController,
        events: EventLog,
        approvals: ApprovalCenter,
    ) -> None:
        self._model = model
        self._repo_controller = repo_controller
        self._pc_controller = pc_controller
        self._events = events
        self._approvals = approvals
        self._active_sessions: set[agents.Session] = set()

    async def run_repo_task(self, task: str) -> str:
        controller_id = repo_controllers.register(self._repo_controller)
        session_input = RepoSessionInput(controller_id=controller_id)
        agent = build_repo_agent(self._model)
        session = await agent.start_session(
            session_inputs={RepoSessionInput.input_id: session_input}
        )
        self._active_sessions.add(session)
        try:
            return await self._execute(session, "dépôt", task)
        finally:
            self._active_sessions.discard(session)
            await session.cancel()
            repo_controllers.unregister(controller_id)

    async def run_pc_task(self, task: str) -> str:
        controller_id = pc_controllers.register(self._pc_controller)
        session_input = PCSessionInput(controller_id=controller_id)
        agent = build_pc_agent(self._model)
        session = await agent.start_session(session_inputs={PCSessionInput.input_id: session_input})
        self._active_sessions.add(session)
        try:
            return await self._execute(session, "PC", task)
        finally:
            self._active_sessions.discard(session)
            await session.cancel()
            pc_controllers.unregister(controller_id)

    async def _execute(self, session: agents.Session, agent_name: str, task: str) -> str:
        state = await session.run(task, on_event=lambda event: self._on_event(agent_name, event))
        while isinstance(state, agents.Blocked):
            turn = session.turn(state.turn_id)
            for callback in state.callbacks:
                request = getattr(callback, "request", None)
                tool = getattr(request, "tool", None)
                approved = await self._approvals.request(
                    agent=agent_name,
                    turn_id=getattr(callback, "turn_id", None) or state.turn_id,
                    callback_id=callback.id,
                    title=callback.title,
                    tool=getattr(tool, "id", callback.title),
                    arguments=getattr(request, "input", {}),
                )
                answer = (
                    agents.AllowApproval()
                    if approved
                    else agents.DenyApproval(reason="Action refusée dans l’interface locale")
                )
                await turn.answer(callback.id, answer)
            state = await turn.result(
                after=state,
                on_event=lambda event: self._on_event(agent_name, event),
            )
        if isinstance(state, agents.Completed):
            return state.text or "Action terminée."
        if isinstance(state, agents.Interrupted):
            return "Action interrompue."
        if isinstance(state, agents.Failed):
            self._events.emit("error", "L’agent spécialisé a échoué", agent=agent_name)
            return "L’agent spécialisé a échoué. Aucune autre action n’a été lancée."
        return "L’agent s’est arrêté sans résultat exploitable."

    async def _on_event(self, agent_name: str, event: Any) -> None:
        if not isinstance(event, agents.EntryCompleted):
            return
        entry = event.entry
        if isinstance(entry, agents.ToolCallEntry):
            self._events.emit(
                "tool",
                entry.name,
                agent=agent_name,
                data={"arguments": sanitize(entry.arguments)},
            )
        elif isinstance(entry, agents.MessageEntry) and entry.role == "assistant":
            self._events.emit("message", entry.text, agent=agent_name)
        elif "Tool" in type(entry).__name__ and "Result" in type(entry).__name__:
            self._events.emit(
                "tool_result",
                type(entry).__name__,
                agent=agent_name,
                data=sanitize(entry.model_dump(mode="json")),
            )

    async def cancel_all(self) -> None:
        self._approvals.cancel_all()
        for session in list(self._active_sessions):
            await session.cancel()
        self._active_sessions.clear()


class SimulatedAgentRunner:
    def __init__(
        self,
        *,
        repo_controller: RepoController,
        pc_controller: PCController,
        events: EventLog,
        approvals: ApprovalCenter,
    ) -> None:
        self._repo_controller = repo_controller
        self._pc_controller = pc_controller
        self._events = events
        self._approvals = approvals

    async def run_repo_task(self, task: str) -> str:
        lowered = task.lower()
        command = "git diff" if "diff" in lowered else "git status"
        if "test" in lowered:
            command = "python -m pytest"
        return await self._run_action(
            agent="dépôt",
            tool="repo_run_command",
            title=f"Commande dépôt : {command}",
            arguments={"command": command},
            action=partial(self._repo_controller.run_command, command),
        )

    async def run_pc_task(self, task: str) -> str:
        lowered = task.lower()
        if "ouvre" in lowered and ("calc" in lowered or "calcul" in lowered):
            tool = "pc_launch_app"
            title = "Ouvrir la Calculatrice simulée"
            arguments = {"app": "calculatrice"}
            action = partial(self._pc_controller.launch_app, "calculatrice")
        elif "ouvre" in lowered and ("note" in lowered or "bloc" in lowered):
            tool = "pc_launch_app"
            title = "Ouvrir le Bloc-notes simulé"
            arguments = {"app": "bloc-notes"}
            action = partial(self._pc_controller.launch_app, "bloc-notes")
        elif "fichier" in lowered or "dossier" in lowered:
            tool = "pc_list_files"
            title = "Lister le dossier VoxLab-Playground simulé"
            arguments = {"path": "."}
            action = partial(self._pc_controller.list_files, ".")
        else:
            tool = "pc_system_info"
            title = "Lire les informations système simulées"
            arguments = {}
            action = self._pc_controller.system_info
        return await self._run_action(
            agent="PC",
            tool=tool,
            title=title,
            arguments=arguments,
            action=action,
        )

    async def _run_action(
        self, *, agent: str, tool: str, title: str, arguments: Any, action: Any
    ) -> str:
        identifier = uuid.uuid4().hex
        self._events.emit("tool", title, agent=agent, data={"arguments": arguments})
        approved = await self._approvals.request(
            agent=agent,
            turn_id=identifier,
            callback_id=identifier,
            title=title,
            tool=tool,
            arguments=arguments,
        )
        if not approved:
            return "Action refusée. Aucune modification n’a été effectuée."
        try:
            result = action()
        except Exception as exc:
            self._events.emit("error", str(exc), agent=agent)
            return f"Action bloquée par la politique de sécurité : {exc}"
        self._events.emit("tool_result", str(result), agent=agent)
        return f"Action simulée terminée : {result}"

    async def cancel_all(self) -> None:
        self._approvals.cancel_all()
