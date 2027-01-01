import asyncio
from pathlib import Path

import httpx

from voxlab.config import Settings
from voxlab.runtime import VoxLabRuntime
from voxlab.server import create_app


async def wait_for_approval(runtime: VoxLabRuntime) -> str:
    for _ in range(200):
        event = next(
            (event for event in runtime.events.after(0) if event["kind"] == "approval"),
            None,
        )
        if event is not None:
            return event["data"]["approval_id"]
        await asyncio.sleep(0.01)
    raise AssertionError("Aucune approbation reçue")


async def test_local_interface_authentication_and_approval(tmp_path: Path) -> None:
    settings = Settings(
        mode="simulated",
        repo_path=tmp_path / "repo",
        playground_path=tmp_path / "pc",
        database_path=tmp_path / "events.db",
        model="mistral-large-4",
    )
    runtime = VoxLabRuntime(settings)
    app = create_app(runtime)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:8765") as client:
        response = await client.get("/api/events")
        assert response.status_code == 403
        response = await client.get("/")
        assert response.status_code == 200
        assert "voxlab_session" in response.headers["set-cookie"]
        response = await client.get("/api/events", headers={"Origin": "https://attaquant.example"})
        assert response.status_code == 403
        response = await client.post("/api/voice/start")
        assert response.status_code == 200
        task = asyncio.create_task(
            client.post("/api/text", json={"text": "PC, informations système"})
        )
        approval_id = await wait_for_approval(runtime)
        response = await client.post(
            f"/api/approvals/{approval_id}",
            json={"decision": "allow"},
        )
        assert response.status_code == 200
        response = await task
        assert response.status_code == 200
        assert "simulée" in response.json()["answer"]
        response = await client.get("/api/events")
        assert response.status_code == 200
        assert response.json()["running"] is True
        await client.post("/api/voice/stop")
    await runtime.close()
