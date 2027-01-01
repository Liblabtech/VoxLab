import asyncio
from pathlib import Path
from types import SimpleNamespace

from mistralai import agents

from voxlab.agents.common import RepoSessionInput, repo_controllers
from voxlab.agents.manager import SdkAgentRunner
from voxlab.approvals import ApprovalCenter
from voxlab.controllers import SimulatedPCController, SimulatedRepoController
from voxlab.events import EventLog


class FakeTurn:
    def __init__(self, completed) -> None:
        self.completed = completed
        self.answers = []

    async def answer(self, callback_id, answer) -> None:
        self.answers.append((callback_id, answer))

    async def result(self, *, after, on_event):
        return self.completed


class FakeSession:
    def __init__(self, blocked, completed) -> None:
        self.blocked = blocked
        self.turn_handle = FakeTurn(completed)
        self.cancelled = False

    async def run(self, task, *, on_event):
        return self.blocked

    def turn(self, turn_id):
        return self.turn_handle

    async def cancel(self) -> None:
        self.cancelled = True


class FakeAgent:
    def __init__(self, session) -> None:
        self.session = session
        self.kwargs = None

    async def start_session(self, **kwargs):
        self.kwargs = kwargs
        return self.session


async def wait_for_approval(approvals: ApprovalCenter) -> None:
    for _ in range(200):
        if approvals.pending_count:
            return
        await asyncio.sleep(0.01)
    raise AssertionError("Aucune approbation reçue")


async def test_sdk_runner_waits_for_local_approval(tmp_path: Path, monkeypatch) -> None:
    callback = SimpleNamespace(
        id="callback-1",
        turn_id="turn-1",
        title="Exécuter git status",
        request=SimpleNamespace(
            tool=SimpleNamespace(id="client.repo_run_command"),
            input={"command": "git status"},
        ),
    )
    blocked = agents.Blocked(
        session_id="session-1",
        turn_id="turn-1",
        cursor="cursor-1",
        text=None,
        callbacks=(callback,),
    )
    completed = agents.Completed(
        session_id="session-1",
        turn_id="turn-1",
        cursor="cursor-2",
        text="Terminé",
        output=None,
    )
    session = FakeSession(blocked, completed)
    agent = FakeAgent(session)
    monkeypatch.setattr("voxlab.agents.manager.build_repo_agent", lambda model: agent)
    events = EventLog(tmp_path / "events.db")
    approvals = ApprovalCenter(events)
    runner = SdkAgentRunner(
        model="mistral-large-4",
        repo_controller=SimulatedRepoController(tmp_path / "repo"),
        pc_controller=SimulatedPCController(tmp_path / "pc"),
        events=events,
        approvals=approvals,
    )
    task = asyncio.create_task(runner.run_repo_task("Montre le statut"))
    await wait_for_approval(approvals)
    event = next(event for event in events.after(0) if event["kind"] == "approval")
    approvals.resolve(event["data"]["approval_id"], "allow")
    assert await task == "Terminé"
    assert isinstance(session.turn_handle.answers[0][1], agents.AllowApproval)
    assert session.cancelled
    session_input = agent.kwargs["session_inputs"][RepoSessionInput.input_id]
    try:
        repo_controllers.get(session_input.controller_id)
    except RuntimeError:
        pass
    else:
        raise AssertionError("Le contrôleur aurait dû être libéré")
    events.close()
