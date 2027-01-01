import asyncio
import subprocess
from pathlib import Path

from voxlab.agents.common import repo_controllers
from voxlab.agents.manager import SimulatedAgentRunner
from voxlab.agents.pc import build_pc_agent
from voxlab.agents.repo import build_repo_agent
from voxlab.approvals import ApprovalCenter
from voxlab.controllers import SimulatedPCController, SimulatedRepoController
from voxlab.events import EventLog


async def wait_for_approval(approvals: ApprovalCenter) -> None:
    for _ in range(200):
        if approvals.pending_count:
            return
        await asyncio.sleep(0.01)
    raise AssertionError("Aucune approbation reçue")


def approval_id(events: EventLog) -> str:
    event = next(event for event in events.after(0) if event["kind"] == "approval")
    return event["data"]["approval_id"]


def make_runner(tmp_path: Path) -> tuple[SimulatedAgentRunner, ApprovalCenter, EventLog]:
    repo_path = tmp_path / "repo"
    pc_path = tmp_path / "pc"
    repo_path.mkdir()
    pc_path.mkdir()
    subprocess.run(["git", "init"], cwd=repo_path, capture_output=True, check=True)
    events = EventLog(tmp_path / "events.db")
    approvals = ApprovalCenter(events)
    runner = SimulatedAgentRunner(
        repo_controller=SimulatedRepoController(repo_path),
        pc_controller=SimulatedPCController(pc_path),
        events=events,
        approvals=approvals,
    )
    return runner, approvals, events


async def test_denied_repo_action_does_not_run(tmp_path: Path) -> None:
    runner, approvals, events = make_runner(tmp_path)
    task = asyncio.create_task(runner.run_repo_task("dépôt, statut Git"))
    await wait_for_approval(approvals)
    approvals.resolve(approval_id(events), "deny")
    result = await task
    assert "refusée" in result
    assert not any(event["kind"] == "tool_result" for event in events.after(0))
    events.close()


async def test_allowed_pc_action_runs_in_simulation(tmp_path: Path) -> None:
    runner, approvals, events = make_runner(tmp_path)
    task = asyncio.create_task(runner.run_pc_task("PC, ouvre la Calculatrice"))
    await wait_for_approval(approvals)
    approvals.resolve(approval_id(events), "allow")
    result = await task
    assert "simulée" in result
    assert any(event["kind"] == "tool_result" for event in events.after(0))
    events.close()


async def test_cancelling_session_denies_pending_action(tmp_path: Path) -> None:
    runner, approvals, events = make_runner(tmp_path)
    task = asyncio.create_task(runner.run_pc_task("PC, informations système"))
    await wait_for_approval(approvals)
    await runner.cancel_all()
    result = await task
    assert "refusée" in result
    events.close()


def test_agent_permission_mode_is_ask() -> None:
    assert build_repo_agent("mistral-large-4").permission_mode == "ask"
    assert build_pc_agent("mistral-large-4").permission_mode == "ask"


def test_controller_registry_lifecycle(tmp_path: Path) -> None:
    controller = SimulatedRepoController(tmp_path)
    controller_id = repo_controllers.register(controller)
    assert repo_controllers.get(controller_id) is controller
    repo_controllers.unregister(controller_id)
    try:
        repo_controllers.get(controller_id)
    except RuntimeError:
        pass
    else:
        raise AssertionError("Le contrôleur aurait dû être supprimé")
