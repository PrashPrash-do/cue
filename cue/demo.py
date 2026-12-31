"""Safe practice desktop used by Demo mode.

Nothing in this file touches the real screen. The browser draws a small desktop
from the state objects sent here, and the same step/approval event contract is
used by the real computer-use agent.
"""

from __future__ import annotations

import asyncio
from copy import deepcopy
from typing import Any, Awaitable, Callable

from .safety import assess

Emit = Callable[[dict[str, Any]], Awaitable[None]]
WaitApproval = Callable[[str], Awaitable[bool]]

DEMO_SUGGESTIONS = [
    "Write a note with my grocery list",
    "Calculate 48 × 7 in the calculator",
    "Show me where to change the theme",
    "Delete the Weekend ideas note",
]


def detect_scenario(task: str) -> str | None:
    text = (task or "").lower()
    if "note" in text and any(word in text for word in ("delete", "remove", "trash", "erase")):
        return "delete"
    if any(
        word in text
        for word in ("calculator", "calculate", "multiply", "compute", "48 × 7", "48 x 7", "48*7", "336")
    ):
        return "calc"
    if any(word in text for word in ("theme", "dark mode", "light mode", "appearance")):
        return "theme"
    if any(word in text for word in ("note", "grocery", "groceries", "shopping list", "to-do", "todo")):
        return "notes"
    return None


def initial_state(scenario: str | None = None) -> dict[str, Any]:
    notes = ["Weekend ideas", "Groceries"] if scenario == "delete" else ["Weekend ideas"]
    return {
        "note_open": False,
        "note_new": False,
        "existing_notes": notes,
        "selected_note": "Weekend ideas",
        "view_title": "Weekend ideas",
        "view_body": "Farmers market on Saturday.\nCall Mom on Sunday.",
        "draft_title": "",
        "draft_body": "",
        "note_flash": "",
        "calc_open": False,
        "calc_display": "0",
        "calc_expression": "",
        "calc_flash": False,
        "settings_focus": False,
    }


def _notes_plan() -> list[dict[str, Any]]:
    return [
        {
            "kind": "click",
            "title": "Open Notes",
            "detail": "From the desktop",
            "focus": "[data-cue='notes-icon']",
            "action": {"action": "click", "x": 64, "y": 300, "label": "Notes", "risk": "none"},
            "say": "Opening Notes.",
            "state": {"note_open": True, "note_new": False, "selected_note": "Weekend ideas"},
            "result": "Notes opened",
        },
        {
            "kind": "click",
            "title": "Start a new note",
            "detail": "Choose “New note”",
            "focus": "[data-cue='notes-new']",
            "action": {"action": "click", "x": 764, "y": 208, "label": "New note", "risk": "none"},
            "say": "Starting a new note.",
            "state": {"note_new": True, "draft_title": "", "draft_body": "", "note_flash": ""},
            "result": "Blank note ready",
        },
        {
            "kind": "type",
            "title": "Title the note",
            "detail": "Type “Groceries”",
            "focus": "[data-cue='note-title']",
            "typing": "Groceries",
            "action": {"action": "type", "text": "Groceries"},
            "say": "Calling it Groceries.",
            "state": {"draft_title": "Groceries"},
            "delay": 0.75,
            "result": "Title entered",
        },
        {
            "kind": "type",
            "title": "Write the list",
            "detail": "Milk, eggs, bread, coffee",
            "focus": "[data-cue='note-body']",
            "typing": "Milk, eggs, bread, coffee",
            "action": {"action": "type", "text": "Milk, eggs, bread, coffee"},
            "say": "Writing your grocery list.",
            "state": {"draft_body": "Milk, eggs, bread, coffee"},
            "delay": 1.35,
            "result": "List entered",
        },
        {
            "kind": "click",
            "title": "Save the note",
            "detail": "Choose “Save note”",
            "focus": "[data-cue='note-save']",
            "action": {"action": "click", "x": 760, "y": 305, "label": "Save note", "risk": "none"},
            "say": "Saving it to Notes.",
            "state": {
                "note_new": False,
                "existing_notes": ["Weekend ideas", "Groceries"],
                "selected_note": "Groceries",
                "view_title": "Groceries",
                "view_body": "Milk, eggs, bread, coffee",
                "note_flash": "Saved to Notes",
            },
            "delay": 0.95,
            "result": "Saved",
        },
    ]


def _delete_plan() -> list[dict[str, Any]]:
    return [
        {
            "kind": "click",
            "title": "Open Notes",
            "detail": "From the desktop",
            "focus": "[data-cue='notes-icon']",
            "action": {"action": "click", "x": 64, "y": 300, "label": "Notes", "risk": "none"},
            "say": "Opening Notes.",
            "state": {"note_open": True, "note_new": False, "note_flash": ""},
            "result": "Notes opened",
        },
        {
            "kind": "click",
            "title": "Select “Weekend ideas”",
            "detail": "Pick the saved note",
            "focus": "[data-cue='note-item-0']",
            "action": {"action": "click", "x": 400, "y": 332, "label": "Weekend ideas", "risk": "none"},
            "say": "Selecting the note.",
            "state": {
                "selected_note": "Weekend ideas",
                "view_title": "Weekend ideas",
                "view_body": "Farmers market on Saturday.\nCall Mom on Sunday.",
            },
            "result": "Note selected",
        },
        {
            "kind": "click",
            "title": "Delete the note",
            "detail": "Choose “Delete note”",
            "focus": "[data-cue='note-delete']",
            "action": {"action": "click", "x": 743, "y": 515, "label": "Delete note", "risk": "delete"},
            "say": "This step removes the note, so I will ask first.",
            "approval_note": "This removes “Weekend ideas” from Notes.",
            "state": {
                "existing_notes": ["Groceries"],
                "selected_note": "Groceries",
                "view_title": "Groceries",
                "view_body": "Milk, eggs, bread, coffee",
                "note_flash": "Moved to Trash",
            },
            "delay": 0.95,
            "result": "Moved to Trash",
        },
    ]


def _calc_plan() -> list[dict[str, Any]]:
    def key_step(selector: str, display: str, expression: str, key_name: str, result: str, flash: bool = False) -> dict[str, Any]:
        return {
            "kind": "click",
            "title": f"Press {key_name}",
            "detail": "Calculator key",
            "focus": selector,
            "action": {"action": "click", "x": 500, "y": 500, "label": key_name, "risk": "none"},
            "say": "",
            "state": {"calc_display": display, "calc_expression": expression, "calc_flash": flash},
            "delay": 0.55 if not flash else 0.9,
            "result": result,
        }

    return [
        {
            "kind": "click",
            "title": "Open Calculator",
            "detail": "From the desktop",
            "focus": "[data-cue='calc-icon']",
            "action": {"action": "click", "x": 64, "y": 410, "label": "Calculator", "risk": "none"},
            "say": "Opening Calculator.",
            "state": {"calc_open": True},
            "result": "Calculator opened",
        },
        key_step("[data-cue='calc-4']", "4", "4", "4", "4"),
        key_step("[data-cue='calc-8']", "48", "48", "8", "48"),
        key_step("[data-cue='calc-multiply']", "48", "48 ×", "×", "Multiplication"),
        key_step("[data-cue='calc-7']", "7", "48 × 7", "7", "7"),
        key_step("[data-cue='calc-equals']", "336", "48 × 7 =", "=", "336", flash=True),
    ]


GUIDES: dict[str, dict[str, str]] = {
    "theme": {
        "focus": "[data-cue='settings-icon']",
        "label": "Settings",
        "title": "Point to “Settings”",
        "say": "Open Settings here, then choose Appearance to change the theme. You can pick Light, Dark, or Automatic there.",
    },
    "notes": {
        "focus": "[data-cue='notes-icon']",
        "label": "Notes",
        "title": "Point to “Notes”",
        "say": "Open Notes here and choose New note. Type a title and your text, then choose Save note. That is all it takes.",
    },
    "calc": {
        "focus": "[data-cue='calc-icon']",
        "label": "Calculator",
        "title": "Point to “Calculator”",
        "say": "Open Calculator here. Press the number keys, then the × key, then the second number and =. For 48 × 7, the answer is 336.",
    },
    "delete": {
        "focus": "[data-cue='notes-icon']",
        "label": "Notes",
        "title": "Point to “Notes”",
        "say": "Open Notes here, select the note you want, then choose Delete note. Cue will always ask before a delete step runs.",
    },
}


def _unsupported_text(mode: str, scenario: str | None) -> str:
    if scenario == "theme" and mode != "show":
        return "That is a guide task. Switch to Show me and run it again. In the demo, Cue can only point to the theme setting."
    return (
        "In Demo mode I can write a grocery note, calculate 48 × 7, show you the theme setting, "
        "or delete a note with approval. Connect a local or cloud model in Settings to work on your real desktop."
    )


async def run_demo_task(
    task: str,
    mode: str,
    safety_mode: str,
    emit: Emit,
    wait_for_approval: WaitApproval,
    stop_event: asyncio.Event,
) -> None:
    scenario = detect_scenario(task)
    initial = initial_state(scenario)

    await emit(
        {
            "type": "session",
            "task": task,
            "mode": mode,
            "live": False,
            "provider": "demo",
            "model": "Practice desktop",
        }
    )
    await emit({"type": "state", "state": deepcopy(initial)})

    if scenario is None or (scenario == "theme" and mode != "show"):
        text = _unsupported_text(mode, scenario)
        await emit({"type": "message", "role": "assistant", "kind": "note", "text": text})
        await emit({"type": "speak", "text": text})
        await emit(
            {
                "type": "done",
                "status": "unsupported",
                "ok": False,
                "summary": text,
                "steps": 0,
            }
        )
        return

    # ---------- Show me: point and explain only ----------
    if mode == "show":
        guide = GUIDES.get(scenario) or GUIDES["notes"]
        await emit(
            {
                "type": "step",
                "index": 1,
                "action": "point",
                "step_kind": "point",
                "title": guide["title"],
                "detail": "Guide only — nothing is clicked.",
                "say": guide["say"],
                "focus": guide["focus"],
                "status": "active",
            }
        )
        await asyncio.sleep(0.8)
        if stop_event.is_set():
            raise asyncio.CancelledError()
        await emit(
            {
                "type": "pointer",
                "selector": guide["focus"],
                "label": guide["label"],
                "say": guide["say"],
            }
        )
        await emit(
            {
                "type": "step",
                "index": 1,
                "action": "point",
                "step_kind": "point",
                "title": guide["title"],
                "status": "done",
                "result": "Pointed",
            }
        )
        await emit({"type": "message", "role": "assistant", "kind": "final", "text": guide["say"]})
        await emit({"type": "speak", "text": guide["say"]})
        await emit(
            {
                "type": "done",
                "status": "completed",
                "ok": True,
                "summary": guide["say"],
                "steps": 1,
            }
        )
        return

    # ---------- Act: scripted sandbox task ----------
    if scenario == "notes":
        plan = _notes_plan()
        summary = "I wrote and saved your grocery list in Notes. It has milk, eggs, bread, and coffee."
    elif scenario == "delete":
        plan = _delete_plan()
        summary = "Deleted “Weekend ideas” from Notes. “Groceries” is still there. Nothing on your real computer changed."
    else:
        plan = _calc_plan()
        summary = "48 × 7 = 336. The Calculator shows 336."

    state = deepcopy(initial)
    total = len(plan)

    for index, item in enumerate(plan, start=1):
        if stop_event.is_set():
            raise asyncio.CancelledError()

        active: dict[str, Any] = {
            "type": "step",
            "index": index,
            "action": item["action"]["action"],
            "step_kind": item["kind"],
            "action_label": item["action"].get("label", ""),
            "title": item["title"],
            "detail": item.get("detail", ""),
            "say": item.get("say", ""),
            "status": "active",
        }
        if item.get("focus"):
            active["focus"] = item["focus"]
        if item.get("typing"):
            active["typing"] = item["typing"]
        await emit(active)

        decision = assess(item["action"], safety_mode)
        if decision.required:
            reason = decision.reason
            if item.get("approval_note"):
                reason = item["approval_note"] + " " + reason
            approval_id = f"demo-{index}"
            await emit(
                {
                    "type": "approval",
                    "id": approval_id,
                    "step": index,
                    "title": item["title"],
                    "detail": item.get("detail", ""),
                    "reason": reason,
                    "action": item["action"],
                }
            )
            approved = await wait_for_approval(approval_id)
            if not approved or stop_event.is_set():
                await emit(
                    {
                        "type": "step",
                        "index": index,
                        "action": item["action"]["action"],
                        "step_kind": item["kind"],
                        "title": item["title"],
                        "status": "denied",
                    }
                )
                text = "Stopped before that step. Nothing changed in the demo."
                await emit({"type": "message", "role": "assistant", "kind": "final", "text": text})
                await emit({"type": "speak", "text": text})
                await emit(
                    {
                        "type": "done",
                        "status": "stopped",
                        "ok": False,
                        "summary": text,
                        "steps": index - 1,
                    }
                )
                return

        await asyncio.sleep(float(item.get("delay", 0.72)))
        if stop_event.is_set():
            raise asyncio.CancelledError()
        state.update(item.get("state", {}))
        await emit({"type": "state", "state": deepcopy(state)})
        await emit(
            {
                "type": "step",
                "index": index,
                "action": item["action"]["action"],
                "step_kind": item["kind"],
                "title": item["title"],
                "status": "done",
                "result": item.get("result", ""),
            }
        )
        await asyncio.sleep(0.16)

    await emit({"type": "message", "role": "assistant", "kind": "final", "text": summary})
    await emit({"type": "speak", "text": summary})
    await emit(
        {
            "type": "done",
            "status": "completed",
            "ok": True,
            "summary": summary,
            "steps": total,
        }
    )
