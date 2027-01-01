import subprocess
from pathlib import Path

import pytest

from voxlab.agents.manager import SimulatedAgentRunner
from voxlab.approvals import ApprovalCenter
from voxlab.controllers import SimulatedPCController, SimulatedRepoController
from voxlab.events import EventLog
from voxlab.voice import SimulatedVoiceService
from voxlab.voice_real import FRENCH_INSTRUCTIONS, RealVoiceService, build_voice_tools


class FakeRunner:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    async def run_repo_task(self, task: str) -> str:
        self.calls.append(("dépôt", task))
        return f"dépôt:{task}"

    async def run_pc_task(self, task: str) -> str:
        self.calls.append(("PC", task))
        return f"PC:{task}"

    async def cancel_all(self) -> None:
        return None


async def test_voice_tools_delegate_to_specialized_agents() -> None:
    runner = FakeRunner()
    tools = build_voice_tools(runner)
    assert [tool.name for tool in tools] == ["deleguer_au_depot", "deleguer_au_pc"]
    assert await tools[0].invoke('{"task":"statut"}') == "dépôt:statut"
    assert await tools[1].invoke('{"task":"système"}') == "PC:système"
    assert runner.calls == [("dépôt", "statut"), ("PC", "système")]


async def test_real_voice_text_input_is_refused(tmp_path: Path) -> None:
    events = EventLog(tmp_path / "events.db")
    service = RealVoiceService(api_key="test", runner=FakeRunner(), events=events)
    with pytest.raises(RuntimeError):
        await service.send_text("bonjour")
    events.close()


def test_voice_instructions_are_french() -> None:
    assert "Annonce" in FRENCH_INSTRUCTIONS
    assert "deleguer_au_depot" in FRENCH_INSTRUCTIONS
    assert "deleguer_au_pc" in FRENCH_INSTRUCTIONS


async def test_simulated_voice_general_conversation(tmp_path: Path) -> None:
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
    service = SimulatedVoiceService(runner=runner, events=events)
    await service.start()
    answer = await service.send_text("bonjour")
    assert "agent dépôt" in answer
    assert service.running
    await service.stop()
    assert not service.running
    events.close()
