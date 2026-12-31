"""Parse and validate one model-proposed action."""

from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import urlparse

ALIASES = {
    "left_click": "click",
    "leftclick": "click",
    "doubleclick": "double_click",
    "double-click": "double_click",
    "double_click": "double_click",
    "rightclick": "right_click",
    "right-click": "right_click",
    "right_click": "right_click",
    "move": "move",
    "mousemove": "move",
    "move_mouse": "move",
    "drag": "drag",
    "typewrite": "type",
    "write": "type",
    "input": "type",
    "type_text": "type",
    "type": "type",
    "press": "key",
    "press_key": "key",
    "keypress": "key",
    "key": "key",
    "hotkey": "hotkey",
    "shortcut": "hotkey",
    "press_hotkey": "hotkey",
    "scroll": "scroll",
    "wait": "wait",
    "sleep": "wait",
    "open_app": "open_app",
    "launch_app": "open_app",
    "launch": "open_app",
    "open_application": "open_app",
    "open_url": "open_url",
    "navigate": "open_url",
    "goto": "open_url",
    "open": "open_url",
    "done": "done",
    "finish": "done",
    "finished": "done",
    "complete": "done",
    "final": "done",
    "final_answer": "done",
    "ask": "ask",
    "question": "ask",
    "point": "point",
    "pointer": "point",
    "highlight": "point",
}
KNOWN = set(ALIASES.values())


class ActionFormatError(ValueError):
    """The model reply could not be used as one safe action."""


def extract_json(text: Any) -> dict[str, Any]:
    """Find one JSON object in a model reply, tolerating code fences."""
    if isinstance(text, dict):
        return text
    if not isinstance(text, str):
        raise ActionFormatError("The reply was not text.")
    raw = text.strip().lstrip("\ufeff")
    if not raw:
        raise ActionFormatError("The reply was empty.")

    fenced = re.search(r"```(?:json)?\s*(.*?)```", raw, re.S | re.I)
    candidates = [fenced.group(1).strip()] if fenced else []
    candidates.append(raw)

    for candidate in candidates:
        try:
            value = json.loads(candidate)
            if isinstance(value, dict):
                return value
        except (ValueError, TypeError):
            pass

    # Scan for the first balanced object, respecting strings and escapes.
    start = raw.find("{")
    while start != -1:
        depth = 0
        in_string = False
        escaped = False
        for i in range(start, len(raw)):
            ch = raw[i]
            if in_string:
                if escaped:
                    escaped = False
                elif ch == "\\":
                    escaped = True
                elif ch == '"':
                    in_string = False
                continue
            if ch == '"':
                in_string = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    try:
                        value = json.loads(raw[start : i + 1])
                        if isinstance(value, dict):
                            return value
                    except (ValueError, TypeError):
                        pass
                    break
        start = raw.find("{", start + 1)

    raise ActionFormatError("No JSON object was found in the reply.")


def _num(value: Any, field: str) -> float:
    if isinstance(value, bool):
        raise ActionFormatError(f"'{field}' must be a number.")
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip().rstrip("%"))
        except ValueError:
            pass
    raise ActionFormatError(f"'{field}' must be a number.")


def _coord(action: dict[str, Any], field: str) -> int:
    value = _num(action.get(field), field)
    if value < 0 or value > 1000:
        raise ActionFormatError(f"'{field}' must be between 0 and 1000.")
    return int(round(value))


def _text(value: Any, limit: int = 4000) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        value = str(value)
    return value.strip()[:limit]


def _keys(value: Any) -> list[str]:
    if isinstance(value, str):
        parts = re.split(r"\+|\s+then\s+|,", value, flags=re.I)
    elif isinstance(value, (list, tuple)):
        parts = []
        for item in value:
            parts.extend(re.split(r"\+", str(item)))
    else:
        raise ActionFormatError("'keys' must be a list such as ['mod', 'c'].")
    keys = [_text(p, 30).lower() for p in parts if _text(p, 30)]
    if not keys:
        raise ActionFormatError("'keys' is empty.")
    if len(keys) > 5:
        raise ActionFormatError("Too many keys in one shortcut.")
    return keys


def normalize_action(raw: Any) -> dict[str, Any]:
    """Return a clean action dict or raise ActionFormatError."""
    data = extract_json(raw)
    data = dict(data)

    # Find the action name before flattening arguments, so an outer
    # {"name":"open_app","arguments":{"name":"Notes"}} keeps "open_app".
    candidate = data.get("action")
    if not isinstance(candidate, dict) and not _text(candidate, 40):
        candidate = None
        for alt in ("name", "tool", "type"):
            value = _text(data.get(alt), 40).lower().replace(" ", "_")
            if value in ALIASES:
                candidate = data.get(alt)
                break

    # Some models nest arguments under "args" or "parameters".
    for container in ("args", "arguments", "parameters", "params", "input"):
        nested = data.get(container)
        if isinstance(nested, dict):
            for key, value in nested.items():
                if key == "action":
                    continue
                data[key] = value

    if isinstance(candidate, dict):
        nested = candidate
        data["action"] = nested.get("action") or nested.get("name") or nested.get("type")
        for key, value in nested.items():
            if key not in ("action", "name", "type"):
                data.setdefault(key, value)
    elif candidate is not None:
        data["action"] = candidate

    name_raw = data.get("action")
    if not name_raw:
        for alt in ("name", "tool", "type"):
            value = _text(data.get(alt), 40).lower()
            if value in ALIASES:
                name_raw = value
                break
    name = _text(name_raw, 40).lower().replace(" ", "_")
    if not name:
        raise ActionFormatError("The reply has no 'action'.")
    name = ALIASES.get(name, name)
    if name not in KNOWN:
        raise ActionFormatError(f"Unknown action '{name}'.")

    out: dict[str, Any] = {"action": name}
    for key in ("thought", "say", "label", "risk", "summary", "question", "text", "sensitive"):
        if key in data and data[key] is not None:
            out[key] = data[key] if isinstance(data[key], bool) else _text(data[key], 1500)
    if "thought" in out:
        out["thought"] = _text(out["thought"], 500)
    if "say" in out:
        out["say"] = _text(out["say"], 300)

    if name in ("click", "double_click", "right_click", "point", "move"):
        out["x"] = _coord(data, "x")
        out["y"] = _coord(data, "y")
        if name == "point":
            if not out.get("label"):
                out["label"] = "This spot"
            if not out.get("say"):
                out["say"] = out.get("summary") or "Here it is."
        if name == "click" and "button" in data:
            button = _text(data.get("button"), 12).lower()
            if button in ("left", "right", "middle"):
                out["button"] = button

    elif name == "drag":
        for field in ("from_x", "from_y", "to_x", "to_y"):
            out[field] = _coord(data, field)

    elif name == "type":
        text = data.get("text")
        if text is None:
            text = data.get("value")
        if text is None:
            raise ActionFormatError("'type' needs 'text'.")
        text = str(text)
        if not text:
            raise ActionFormatError("'type' text is empty.")
        if len(text) > 4000:
            raise ActionFormatError("That text is too long for one step.")
        out["text"] = text
        if data.get("sensitive") or data.get("is_secret"):
            out["sensitive"] = True

    elif name == "key":
        key = _text(data.get("key") or data.get("value"), 30).lower()
        key = {"return": "enter", "escape": "esc", "control": "ctrl", "command": "command"}.get(key, key)
        if not key:
            raise ActionFormatError("'key' needs 'key', such as 'enter'.")
        out["key"] = key

    elif name == "hotkey":
        out["keys"] = _keys(data.get("keys") or data.get("key") or data.get("shortcut"))

    elif name == "scroll":
        direction = _text(data.get("direction"), 10).lower()
        if direction not in ("up", "down"):
            raise ActionFormatError("'scroll' direction must be 'up' or 'down'.")
        amount = _num(data.get("amount", 3), "amount")
        out["direction"] = direction
        out["amount"] = max(1, min(20, int(round(amount))))
        if "x" in data and data.get("x") is not None:
            out["x"] = _coord(data, "x")
            out["y"] = _coord(data, "y")

    elif name == "wait":
        seconds = _num(data.get("seconds", data.get("duration", 1)), "seconds")
        out["seconds"] = max(0.1, min(5.0, seconds))

    elif name == "open_app":
        app_name = _text(
            data.get("name") or data.get("app") or data.get("application") or data.get("value"),
            80,
        )
        if not app_name:
            raise ActionFormatError("'open_app' needs an app name.")
        out["name"] = app_name

    elif name == "open_url":
        url = _text(data.get("url") or data.get("value"), 1000)
        if not url:
            raise ActionFormatError("'open_url' needs a URL.")
        if "://" not in url:
            url = "https://" + url
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise ActionFormatError("Only http:// and https:// links can be opened.")
        out["url"] = url

    elif name == "done":
        out["summary"] = _text(data.get("summary") or data.get("message") or data.get("text"), 800) or "Done."

    elif name == "ask":
        out["question"] = _text(data.get("question") or data.get("text") or data.get("message"), 800)
        if not out["question"]:
            raise ActionFormatError("'ask' needs a question.")

    return out


def describe_action(action: dict[str, Any]) -> tuple[str, str]:
    """Return a short human title and detail for the activity log."""
    name = action.get("action", "")
    label = _text(action.get("label"), 60)
    if name == "click":
        return (
            f"Click “{label}”" if label else f"Click at {action.get('x')}, {action.get('y')}",
            "Mouse click",
        )
    if name == "double_click":
        return (f"Double-click “{label}”" if label else "Double-click", "Mouse")
    if name == "right_click":
        return (f"Right-click “{label}”" if label else "Right-click", "Mouse")
    if name == "move":
        return ("Move the pointer", "Mouse")
    if name == "drag":
        return ("Drag on the screen", "Mouse")
    if name == "type":
        text = _text(action.get("text"), 160).replace("\n", " ")
        shown = text if len(text) <= 44 else text[:41].rstrip() + "…"
        return (f"Type “{shown}”", "Keyboard")
    if name == "key":
        key = _text(action.get("key"), 20)
        return (f"Press {key.upper() if len(key) <= 4 else key.title()}", "Keyboard")
    if name == "hotkey":
        keys = " + ".join(_text(k, 16) for k in action.get("keys", []))
        return (f"Press {keys}", "Keyboard")
    if name == "scroll":
        return (f"Scroll {action.get('direction', 'down')}", "Mouse")
    if name == "wait":
        return ("Wait briefly", f"{action.get('seconds', 1):g} seconds")
    if name == "open_app":
        return (f"Open {action.get('name', 'an app')}", "Application")
    if name == "open_url":
        url = _text(action.get("url"), 80)
        return (f"Open {url}", "Browser")
    if name == "point":
        return (f"Point to “{label or 'the control'}”", "Guide only")
    if name == "ask":
        return ("Ask you a question", "Needs your input")
    if name == "done":
        return ("Finish the task", "Done")
    return (name.replace("_", " ").title(), "")
