import secrets
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .runtime import VoxLabRuntime

COOKIE_NAME = "voxlab_session"


class TextRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


class ApprovalRequest(BaseModel):
    decision: Literal["allow", "deny"]


def create_app(runtime: VoxLabRuntime, *, port: int = 8765) -> FastAPI:
    app = FastAPI(title="VoxLab local", docs_url=None, redoc_url=None, openapi_url=None)
    session_token = secrets.token_urlsafe(32)
    expected_origin = f"http://127.0.0.1:{port}"
    static_path = Path(__file__).parent / "static" / "index.html"

    async def authorize(request: Request) -> None:
        cookie = request.cookies.get(COOKIE_NAME, "")
        if not cookie or not secrets.compare_digest(cookie, session_token):
            raise HTTPException(status_code=403, detail="Session locale invalide")
        origin = request.headers.get("origin")
        if origin is not None and origin != expected_origin:
            raise HTTPException(status_code=403, detail="Origine refusée")

    @app.get("/")
    async def index() -> FileResponse:
        response = FileResponse(static_path)
        response.set_cookie(
            COOKIE_NAME,
            session_token,
            httponly=True,
            secure=False,
            samesite="strict",
            path="/",
        )
        return response

    @app.get("/api/events")
    async def get_events(after: int = 0, _: None = Depends(authorize)) -> dict:
        return {
            "mode": runtime.mode,
            "running": runtime.running,
            "events": runtime.events.after(after),
        }

    @app.post("/api/voice/start")
    async def start_voice(_: None = Depends(authorize)) -> dict:
        try:
            await runtime.start_voice()
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"running": runtime.running}

    @app.post("/api/voice/stop")
    async def stop_voice(_: None = Depends(authorize)) -> dict:
        await runtime.stop_voice()
        return {"running": runtime.running}

    @app.post("/api/text")
    async def send_text(payload: TextRequest, _: None = Depends(authorize)) -> dict:
        try:
            answer = await runtime.send_text(payload.text)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"answer": answer}

    @app.post("/api/approvals/{approval_id}")
    async def resolve_approval(
        approval_id: str,
        payload: ApprovalRequest,
        _: None = Depends(authorize),
    ) -> dict:
        try:
            runtime.approvals.resolve(approval_id, payload.decision)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"resolved": True}

    return app
