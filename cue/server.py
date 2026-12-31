"""FastAPI server for Cue's local web interface and agent socket."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import __version__
from .agent import AgentError, CueAgent
from .config import ConfigError, ConfigStore
from .providers import provider_status, test_provider

logger = logging.getLogger("cue")
BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
store = ConfigStore()

app = FastAPI(title="Cue", version=__version__, docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class SettingsRequest(BaseModel):
    provider: str = Field(..., max_length=20)
    model: str | None = Field(default=None, max_length=400)
    base_url: str | None = Field(default=None, max_length=1000)
    api_key: str | None = Field(default=None, max_length=2000)
    clear_key: bool = False
    safety: str | None = Field(default=None, max_length=20)
    custom_instruction: str | None = Field(default=None, max_length=2000)


async def _full_status() -> dict[str, Any]:
    cfg = store.load()
    status = await provider_status(cfg)
    public = store.public(cfg)
    public.update(status)
    return public


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(
        STATIC_DIR / "index.html",
        media_type="text/html",
        headers={"Cache-Control": "no-store"},
    )


@app.get("/favicon.ico")
async def favicon() -> FileResponse:
    return FileResponse(STATIC_DIR / "favicon.svg", media_type="image/svg+xml")


@app.get("/api/health")
async def health() -> dict[str, Any]:
    return {"ok": True, "version": __version__, "service": "cue"}


@app.get("/api/status")
async def get_status() -> JSONResponse:
    return JSONResponse(await _full_status(), headers={"Cache-Control": "no-store"})


@app.post("/api/settings")
async def save_settings(payload: SettingsRequest) -> JSONResponse:
    try:
        store.update(payload.model_dump())
    except ConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JSONResponse(await _full_status(), headers={"Cache-Control": "no-store"})


@app.post("/api/settings/test")
async def check_settings(payload: SettingsRequest) -> JSONResponse:
    try:
        candidate = store.candidate(payload.model_dump())
    except ConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    result = await test_provider(candidate)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


class Connection:
    """One browser tab: a running job, its stop flag, and pending approvals."""

    def __init__(self, websocket: WebSocket) -> None:
        self.ws = websocket
        self.job: asyncio.Task[None] | None = None
        self.stop_event = asyncio.Event()
        self.pending: dict[str, asyncio.Future[bool]] = {}
        self.send_lock = asyncio.Lock()

    async def send(self, event: dict[str, Any]) -> None:
        try:
            async with self.send_lock:
                await self.ws.send_json(event)
        except Exception:
            # The tab closed or the socket broke. Stop acting on the desktop.
            self.stop_event.set()

    def resolve(self, approval_id: str, approved: bool) -> None:
        future = self.pending.get(approval_id)
        if future is not None and not future.done():
            future.set_result(bool(approved))

    async def wait_for_approval(self, approval_id: str) -> bool:
        if self.stop_event.is_set():
            return False
        future: asyncio.Future[bool] = asyncio.get_running_loop().create_future()
        self.pending[approval_id] = future
        try:
            return await future
        finally:
            self.pending.pop(approval_id, None)

    async def stop(self) -> None:
        self.stop_event.set()
        for future in list(self.pending.values()):
            if not future.done():
                future.set_result(False)
        job = self.job
        if job is not None and not job.done():
            job.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await job
        self.job = None

    async def start(self, task: str, mode: str) -> None:
        task = (task or "").strip()
        mode = (mode or "act").strip().lower()
        if not task or len(task) > 2000:
            await self.send(
                {
                    "type": "error",
                    "message": "Enter a task between 1 and 2000 characters.",
                    "hint": "",
                }
            )
            return
        if mode not in ("act", "show"):
            await self.send(
                {"type": "error", "message": "Choose Act or Show me.", "hint": ""}
            )
            return

        await self.stop()
        self.stop_event = asyncio.Event()
        self.pending = {}
        run_id = uuid.uuid4().hex[:10]
        self.job = asyncio.create_task(self._run_job(run_id, task, mode))

    async def _run_job(self, run_id: str, task: str, mode: str) -> None:
        async def emit(event: dict[str, Any]) -> None:
            event.setdefault("run_id", run_id)
            await self.send(event)

        try:
            cfg = store.load()
            if cfg.provider != "demo":
                state = await provider_status(cfg)
                if not state.get("ready"):
                    await emit(
                        {
                            "type": "error",
                            "message": state.get("detail") or "The model is not ready.",
                            "hint": state.get("hint") or "Open Settings to check the connection.",
                        }
                    )
                    return
            agent = CueAgent(
                cfg,
                emit=emit,
                wait_for_approval=self.wait_for_approval,
                stop_event=self.stop_event,
                run_id=run_id,
            )
            await agent.run(task, mode)
        except asyncio.CancelledError:
            await emit({"type": "stopped"})
        except AgentError as exc:
            await emit({"type": "error", "message": exc.message, "hint": exc.hint})
        except Exception as exc:  # never leave the browser hanging
            logger.exception("Cue job failed")
            await emit(
                {
                    "type": "error",
                    "message": "Something went wrong while running the task.",
                    "hint": f"{type(exc).__name__}: {str(exc)[:200]}",
                }
            )
        finally:
            if self.job is asyncio.current_task():
                self.job = None

    async def close(self) -> None:
        await self.stop()


@app.websocket("/ws/{client_id}")
async def agent_socket(websocket: WebSocket, client_id: str) -> None:
    await websocket.accept()
    connection = Connection(websocket)
    try:
        while True:
            try:
                message = await websocket.receive_json()
            except ValueError:
                continue
            if not isinstance(message, dict):
                continue
            kind = message.get("type")
            if kind == "start":
                await connection.start(str(message.get("task") or ""), str(message.get("mode") or "act"))
            elif kind == "approve":
                connection.resolve(str(message.get("id") or ""), True)
            elif kind == "deny":
                connection.resolve(str(message.get("id") or ""), False)
            elif kind == "stop":
                await connection.stop()
    except WebSocketDisconnect:
        pass
    except Exception:
        logger.exception("WebSocket error for %s", client_id)
    finally:
        await connection.close()
