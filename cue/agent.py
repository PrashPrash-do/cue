"""The real computer-use loop: look, decide, approve if needed, act, repeat."""

from __future__ import annotations

import asyncio
from typing import Any, Awaitable, Callable

from .config import Config
from .demo import run_demo_task
from .desktop import DesktopController, DesktopError
from .parser import ActionFormatError, describe_action, normalize_action
from .providers import ModelProvider, ProviderError
from .safety import assess

MAX_STEPS = 20

Emit = Callable[[dict[str, Any]], Awaitable[None]]
WaitApproval = Callable[[str], Awaitable[bool]]


class AgentError(RuntimeError):
    def __init__(self, message: str, hint: str = "") -> None:
        super().__init__(message)
        self.message = message
        self.hint = hint


class CueAgent:
    def __init__(
        self,
        cfg: Config,
        emit: Emit,
        wait_for_approval: WaitApproval,
        stop_event: asyncio.Event,
        run_id: str = "run",
        desktop_factory: Callable[[], Any] | None = None,
        provider_factory: Callable[[Config], Any] | None = None,
    ) -> None:
        self.cfg = cfg
        self.emit = emit
        self.wait_for_approval = wait_for_approval
        self.stop_event = stop_event
        self.run_id = run_id
        self.desktop_factory = desktop_factory or DesktopController
        self.provider_factory = provider_factory or ModelProvider

    async def run(self, task: str, mode: str) -> None:
        if self.cfg.provider == "demo":
            await run_demo_task(
                task,
                mode,
                self.cfg.safety,
                self.emit,
                self.wait_for_approval,
                self.stop_event,
            )
            return
        await self._run_live(task, mode)

    # ---------- helpers ----------
    def _check_stop(self) -> None:
        if self.stop_event.is_set():
            raise asyncio.CancelledError()

    async def _emit_step_done(self, step: int, action_name: str, title: str, result: str = "") -> None:
        await self.emit(
            {
                "type": "step",
                "index": step,
                "action": action_name,
                "title": title,
                "status": "done",
                "result": result,
            }
        )

    async def _finish_with_message(self, step: int, text: str, kind: str = "final", status: str = "completed", ok: bool = True) -> None:
        await self.emit({"type": "message", "role": "assistant", "kind": kind, "text": text})
        await self.emit({"type": "speak", "text": text})
        await self.emit(
            {
                "type": "done",
                "status": status,
                "ok": ok,
                "summary": text,
                "steps": step,
            }
        )

    # ---------- live loop ----------
    async def _run_live(self, task: str, mode: str) -> None:
        await self.emit(
            {
                "type": "session",
                "task": task,
                "mode": mode,
                "live": True,
                "provider": self.cfg.provider,
                "model": self.cfg.model,
            }
        )

        desktop = self.desktop_factory()
        provider = self.provider_factory(self.cfg)
        history: list[dict[str, Any]] = []
        parse_failures = 0
        action_failures = 0
        last_hint = ""

        for step in range(1, MAX_STEPS + 1):
            self._check_stop()

            # 1. See the screen.
            try:
                image_b64, width, height = await asyncio.to_thread(desktop.screenshot)
            except DesktopError as exc:
                raise AgentError(exc.message, exc.hint) from exc
            except Exception as exc:
                raise AgentError(
                    "Cue could not capture your screen.",
                    f"{type(exc).__name__}: {str(exc)[:160]}",
                ) from exc
            self._check_stop()
            await self.emit(
                {
                    "type": "screen",
                    "image": f"data:image/jpeg;base64,{image_b64}",
                    "width": width,
                    "height": height,
                    "step": step,
                }
            )

            # 2. Ask the model for one action.
            try:
                raw = await provider.decide(
                    mode,
                    task,
                    image_b64,
                    history,
                    self.cfg.custom_instruction,
                    step,
                    MAX_STEPS,
                )
            except ProviderError as exc:
                raise AgentError(exc.message, exc.hint) from exc
            self._check_stop()

            raw_value = raw.get("_raw") if isinstance(raw, dict) and "_raw" in raw else raw
            try:
                action = normalize_action(raw_value)
            except ActionFormatError as exc:
                parse_failures += 1
                if parse_failures >= 2:
                    raise AgentError(
                        "The model did not return a usable action.",
                        f"Last problem: {exc} Try again, or switch to a stronger vision model in Settings.",
                    ) from exc
                history.append(
                    {
                        "step": step,
                        "action": "invalid reply",
                        "result": f"invalid ({str(exc)[:120]}). Reply with one JSON action only.",
                    }
                )
                continue
            parse_failures = 0

            name = action["action"]

            # 3a. Show me mode: one point, no input.
            if mode == "show":
                if name in ("done", "ask"):
                    if name == "done":
                        text = action["summary"]
                        await self._finish_with_message(step, text)
                    else:
                        text = action["question"]
                        await self._finish_with_message(step, text, kind="ask", status="needs_input", ok=False)
                    return
                if name != "point":
                    if "x" in action and "y" in action:
                        action = {
                            "action": "point",
                            "x": action["x"],
                            "y": action["y"],
                            "label": action.get("label") or "This spot",
                            "say": action.get("say") or "Here it is.",
                        }
                    else:
                        parse_failures += 1
                        if parse_failures >= 2:
                            raise AgentError(
                                "The model did not point to a control.",
                                "Try again, or switch to a stronger vision model in Settings.",
                            )
                        history.append(
                            {
                                "step": step,
                                "action": "reply was not a point",
                                "result": "Reply with one point action only.",
                            }
                        )
                        continue
                title, detail = describe_action(action)
                say = action.get("say") or "Here it is."
                await self.emit(
                    {
                        "type": "step",
                        "index": step,
                        "action": "point",
                        "step_kind": "point",
                        "title": title,
                        "detail": detail,
                        "say": say,
                        "status": "active",
                    }
                )
                await self.emit(
                    {
                        "type": "pointer",
                        "x": action["x"],
                        "y": action["y"],
                        "label": action.get("label") or "Here",
                        "say": say,
                    }
                )
                await self._emit_step_done(step, "point", title, "Pointed")
                await self._finish_with_message(step, say)
                return

            # 3b. Finish or ask.
            if name == "done":
                await self._finish_with_message(step, action["summary"])
                return
            if name == "ask":
                await self._finish_with_message(
                    step, action["question"], kind="ask", status="needs_input", ok=False
                )
                return

            title, detail = describe_action(action)
            say = action.get("say") or ""

            # 3c. Wait is harmless and does not need approval.
            if name == "wait":
                await self.emit(
                    {
                        "type": "step",
                        "index": step,
                        "action": "wait",
                        "step_kind": "wait",
                        "title": title,
                        "detail": detail,
                        "say": say,
                        "status": "active",
                    }
                )
                seconds = float(action.get("seconds", 1))
                await asyncio.sleep(seconds)
                self._check_stop()
                await self._emit_step_done(step, "wait", title, f"Waited {seconds:g}s")
                history.append({"step": step, "action": title, "result": "ok"})
                continue

            # 4. Show the proposed step, then check whether it needs approval.
            active: dict[str, Any] = {
                "type": "step",
                "index": step,
                "action": name,
                "step_kind": name,
                "action_label": action.get("label", ""),
                "title": title,
                "detail": detail,
                "say": say,
                "status": "active",
            }
            await self.emit(active)

            decision = assess(action, self.cfg.safety)
            if decision.required:
                approval_id = f"{self.run_id}-{step}"
                await self.emit(
                    {
                        "type": "approval",
                        "id": approval_id,
                        "step": step,
                        "title": title,
                        "detail": detail,
                        "reason": decision.reason,
                        "action": {k: v for k, v in action.items() if k not in ("thought",)},
                    }
                )
                approved = await self.wait_for_approval(approval_id)
                self._check_stop()
                if not approved:
                    await self.emit(
                        {
                            "type": "step",
                            "index": step,
                            "action": name,
                            "step_kind": name,
                            "title": title,
                            "status": "denied",
                        }
                    )
                    text = "Stopped before that step. Nothing changed."
                    await self._finish_with_message(step, text, status="stopped", ok=False)
                    return

            # 5. Act on the real desktop.
            self._check_stop()
            try:
                result = await asyncio.to_thread(desktop.execute, action)
                action_failures = 0
            except DesktopError as exc:
                action_failures += 1
                last_hint = exc.hint
                await self.emit(
                    {
                        "type": "step",
                        "index": step,
                        "action": name,
                        "step_kind": name,
                        "title": title,
                        "status": "error",
                        "message": exc.message,
                    }
                )
                history.append(
                    {
                        "step": step,
                        "action": title,
                        "result": f"failed ({exc.message[:120]})",
                    }
                )
                if action_failures >= 3:
                    raise AgentError(
                        "Three actions in a row did not work.",
                        last_hint or "Check that Cue has permission to see and control this computer.",
                    ) from exc
                await asyncio.sleep(0.35)
                continue

            history.append(
                {
                    "step": step,
                    "action": title,
                    "result": "ok" + (f" — {result}" if result else ""),
                }
            )
            await self._emit_step_done(step, name, title, str(result or ""))
            await asyncio.sleep(0.55)

        # Ran out of steps.
        text = (
            f"I reached the {MAX_STEPS}-step limit before finishing. Tell me to continue, "
            "or break the task into smaller steps."
        )
        await self._finish_with_message(step, text, kind="note", status="limit", ok=False)
