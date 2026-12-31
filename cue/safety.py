"""Safety checks for proposed desktop actions.

The model marks its own risky steps, and this module also checks labels and
typed text. A confirmation is a pause, not a guarantee: the user should still
watch the screen while Cue works.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

RISK_REASONS = {
    "send": "This step sends or submits something.",
    "delete": "This step deletes something.",
    "pay": "This step may spend money or confirm a payment.",
    "password": "This step may enter a password, code, or other secret.",
    "publish": "This step publishes or shares something.",
    "install": "This step installs or removes software.",
    "terminal": "This step opens a terminal or runs a command.",
    "account": "This step may change an account or security setting.",
    "other": "Cue marked this step as potentially risky.",
}

RISKY_LABEL_RE = re.compile(
    r"\b(send|submit|delete|remove|erase|trash|pay|buy|purchase|order|transfer|"
    r"withdraw|publish|post|share|upload|install|uninstall|reset|format|"
    r"shutdown|restart|sign\s*out|log\s*out|grant|allow|overwrite|discard|"
    r"place\s+order|confirm\s+payment)\b",
    re.I,
)
TERMINAL_RE = re.compile(
    r"^(terminal|powershell|command prompt|cmd|bash|iTerm2?|warp|konsole|xterm|gnome-terminal)$",
    re.I,
)
CARD_RE = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")
SECRET_PREFIX_RE = re.compile(r"^(sk-|sk_|ghp_|github_pat_|xox[baprs]-|AIza)[A-Za-z0-9_\-]{12,}")
PASSWORD_RE = re.compile(r"\b(password|passcode|seed phrase|recovery phrase|one[- ]time code|2fa code)\b", re.I)
SENSITIVE_FIELD_RE = re.compile(r"password|passcode|secret|token|api[_-]?key|credit|card|ssn", re.I)


@dataclass
class RiskDecision:
    required: bool = False
    reason: str = ""
    hard: bool = False  # Confirm even in auto-run mode.


def _text(value: Any) -> str:
    return str(value or "").strip()


def sensitive_text(text: str) -> str:
    """Return a reason when typed text looks like a secret, else an empty string."""
    compact = (text or "").strip()
    if not compact:
        return ""
    if CARD_RE.search(compact) and len(re.sub(r"\D", "", compact)) >= 13:
        return "This text looks like a payment card number."
    if SECRET_PREFIX_RE.match(compact):
        return "This text looks like a secret API key or access token."
    return ""


def assess(action: dict[str, Any], safety_mode: str) -> RiskDecision:
    """Decide whether one proposed action needs explicit approval."""
    name = _text(action.get("action")).lower()
    if name in ("done", "ask", "point"):
        return RiskDecision()

    if safety_mode == "auto":
        # A few protections cannot be switched off.
        if name == "type":
            reason = sensitive_text(_text(action.get("text")))
            if reason:
                return RiskDecision(True, reason + " Check it before you approve.", True)
            if _text(action.get("risk")).lower() == "password":
                return RiskDecision(True, RISK_REASONS["password"], True)
        if _text(action.get("risk")).lower() == "password":
            return RiskDecision(True, RISK_REASONS["password"], True)
        return RiskDecision()

    if safety_mode == "every" and name not in ("wait", "point"):
        return RiskDecision(True, "You chose to confirm every step before it runs.", False)

    risk = _text(action.get("risk")).lower()
    if risk in RISK_REASONS:
        return RiskDecision(True, RISK_REASONS[risk] + " Check it before you approve.", risk == "password")

    label = _text(action.get("label"))
    if name in ("click", "double_click", "right_click") and label:
        match = RISKY_LABEL_RE.search(label)
        if match:
            word = match.group(1).lower().replace("-", " ")
            if word in ("delete", "remove", "erase", "trash", "overwrite", "discard"):
                reason = RISK_REASONS["delete"]
            elif word in ("pay", "buy", "purchase", "order", "transfer", "withdraw", "place order", "confirm payment"):
                reason = RISK_REASONS["pay"]
            elif word in ("send", "submit"):
                reason = RISK_REASONS["send"]
            elif word in ("publish", "post", "share", "upload"):
                reason = RISK_REASONS["publish"]
            elif word in ("install", "uninstall"):
                reason = RISK_REASONS["install"]
            elif word in ("sign out", "log out", "grant", "allow"):
                reason = RISK_REASONS["account"]
            else:
                reason = RISK_REASONS["other"]
            return RiskDecision(True, reason + " Check it before you approve.", False)

    if name == "open_app":
        app_name = _text(action.get("name") or action.get("app"))
        if TERMINAL_RE.match(app_name):
            return RiskDecision(True, RISK_REASONS["terminal"] + " Check it before you approve.", False)

    if name == "type":
        typed = _text(action.get("text"))
        if action.get("sensitive") or action.get("is_secret"):
            return RiskDecision(True, RISK_REASONS["password"] + " Check it before you approve.", True)
        reason = sensitive_text(typed)
        if reason:
            return RiskDecision(True, reason + " Check it before you approve.", True)
        if SENSITIVE_FIELD_RE.search(_text(action.get("label"))) and PASSWORD_RE.search(_text(action.get("thought"))):
            return RiskDecision(True, RISK_REASONS["password"] + " Check it before you approve.", True)

    if name in ("key", "hotkey"):
        joined = " ".join(_text(k).lower() for k in (action.get("keys") or [action.get("key")]))
        if "ctrl+alt+delete" in joined or "mod+alt+delete" in joined:
            return RiskDecision(True, "This shortcut opens a security screen.", False)

    return RiskDecision()
