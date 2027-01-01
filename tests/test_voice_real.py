import asyncio
from pathlib import Path
from types import SimpleNamespace

from voxlab.events import EventLog
from voxlab.voice_real import RealVoiceService


class FakeRunner:
    def __init__(self) -> None:
        self.cancelled = False

    async def run_repo_task(self, task: str) -> str:
        return task

    async def run_pc_task(self, task: str) -> str:
        return task

    async def cancel_all(self) -> None:
        self.cancelled = True


class FakeSession:
    def __init__(self) -> None:
        self.handlers = {}
        self.closed = False
        self.connected = False
        self.waiter = asyncio.Event()

    def on(self, event, handler) -> None:
        self.handlers[event] = handler

    async def connect(self) -> None:
        self.connected = True

    async def wait(self) -> None:
        await self.waiter.wait()

    async def close(self) -> None:
        self.closed = True
        self.waiter.set()

    def emit(self, event, payload) -> None:
        self.handlers[event](payload)


class FakeSessions:
    def __init__(self) -> None:
        self.session = FakeSession()
        self.kwargs = None

    async def init(self, **kwargs):
        self.kwargs = kwargs
        return self.session


class FakeMistral:
    last = None

    def __init__(self, api_key: str) -> None:
        self.audio = SimpleNamespace(sessions=FakeSessions())
        FakeMistral.last = self


async def test_real_voice_lifecycle_with_fake_transport(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("voxlab.voice_real.Mistral", FakeMistral)
    monkeypatch.setattr("voxlab.voice_real.DefaultAudioInterface", lambda: object())
    events = EventLog(tmp_path / "events.db")
    runner = FakeRunner()
    service = RealVoiceService(api_key="test", runner=runner, events=events)
    await service.start()
    client = FakeMistral.last
    session = client.audio.sessions.session
    assert service.running
    assert session.connected
    assert client.audio.sessions.kwargs["stt"] == {"language": "fr"}
    assert [tool.name for tool in client.audio.sessions.kwargs["tools"]] == [
        "deleguer_au_depot",
        "deleguer_au_pc",
    ]
    session.emit(
        "transcript",
        SimpleNamespace(final=True, role="user", content="Bonjour", id="evt-1"),
    )
    assert any(event["kind"] == "transcript" for event in events.after(0))
    session.waiter.set()
    await asyncio.sleep(0)
    assert not service.running
    await service.stop()
    assert session.closed
    assert runner.cancelled
    assert not service.running
    events.close()
