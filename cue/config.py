"""Local configuration for Cue.

Settings are kept in ~/.cue/config.json (override with CUE_HOME). The API key is
never included in status responses sent to the browser.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from . import __version__

PROVIDER_DEFAULTS: dict[str, dict[str, str]] = {
    "demo": {
        "label": "Demo sandbox",
        "model": "Practice desktop",
        "base_url": "",
    },
    "ollama": {
        "label": "Ollama (local)",
        "model": "qwen3-vl:8b",
        "base_url": "http://localhost:11434",
    },
    "openai": {
        "label": "Cloud model",
        "model": "gpt-4.1-mini",
        "base_url": "https://api.openai.com/v1",
    },
}

SAFETY_LABELS = {
    "risky": "Ask before risky steps",
    "every": "Ask before every step",
    "auto": "Run without asking",
}


class ConfigError(ValueError):
    """A settings value is not valid."""


@dataclass
class Config:
    provider: str = "demo"
    model: str = ""
    base_url: str = ""
    api_key: str = ""
    safety: str = "risky"
    custom_instruction: str = ""


def data_dir() -> Path:
    return Path(os.environ.get("CUE_HOME") or (Path.home() / ".cue")).expanduser()


def _env_provider() -> str:
    value = os.environ.get("CUE_PROVIDER", "demo").strip().lower()
    return value if value in PROVIDER_DEFAULTS else "demo"


def _strip_v1(url: str) -> str:
    clean = url.rstrip("/")
    if clean.endswith("/v1"):
        clean = clean[:-3].rstrip("/")
    return clean


def _clean_text(value: Any, limit: int) -> str:
    return str(value or "").strip()[:limit]


def validate_common(safety: str, custom_instruction: str) -> tuple[str, str]:
    safety = (safety or "risky").strip().lower()
    if safety not in SAFETY_LABELS:
        raise ConfigError("Choose a valid safety mode.")
    custom_instruction = _clean_text(custom_instruction, 600)
    return safety, custom_instruction


def validate_endpoint(provider: str, model: str, base_url: str) -> tuple[str, str]:
    model = _clean_text(model, 120)
    base_url = _clean_text(base_url, 400).rstrip("/")

    if provider not in PROVIDER_DEFAULTS:
        raise ConfigError("Choose a valid model provider.")
    if provider == "demo":
        return "", ""

    if not model:
        raise ConfigError("Enter a model name.")
    parsed = urlparse(base_url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ConfigError("Enter a full server address that starts with http:// or https://.")
    if parsed.username or parsed.password:
        raise ConfigError("Do not put a user name or password in the server address.")
    if parsed.query or parsed.fragment:
        raise ConfigError("Remove the query string or fragment from the server address.")

    if provider == "ollama":
        return model, _strip_v1(base_url)

    host = (parsed.hostname or "").lower()
    if parsed.scheme == "http" and host not in ("localhost", "127.0.0.1", "::1"):
        raise ConfigError(
            "Use https:// for a cloud model server. http:// is allowed only on this computer."
        )
    return model, base_url


def effective_api_key(cfg: Config) -> str:
    """Environment variables take priority over the saved key."""
    if cfg.provider != "openai":
        return ""
    env_key = os.environ.get("CUE_API_KEY", "").strip()
    if env_key:
        return env_key
    host = (urlparse(cfg.base_url).hostname or "").lower()
    if host == "api.openai.com":
        env_key = os.environ.get("OPENAI_API_KEY", "").strip()
        if env_key:
            return env_key
    if host == "openrouter.ai":
        env_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
        if env_key:
            return env_key
    return cfg.api_key.strip()


class ConfigStore:
    def __init__(self, home: Path | None = None) -> None:
        self.home = home or data_dir()
        self.path = self.home / "config.json"

    def load(self) -> Config:
        if self.path.exists():
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    cfg = Config(
                        provider=str(raw.get("provider") or "demo"),
                        model=str(raw.get("model") or ""),
                        base_url=str(raw.get("base_url") or ""),
                        api_key=str(raw.get("api_key") or ""),
                        safety=str(raw.get("safety") or "risky"),
                        custom_instruction=str(raw.get("custom_instruction") or ""),
                    )
                    return self._safe_loaded(cfg)
            except (OSError, ValueError, TypeError):
                pass
        return self._from_environment()

    def _safe_loaded(self, cfg: Config) -> Config:
        if cfg.provider not in PROVIDER_DEFAULTS:
            cfg.provider = "demo"
        try:
            cfg.safety, cfg.custom_instruction = validate_common(
                cfg.safety, cfg.custom_instruction
            )
        except ConfigError:
            cfg.safety, cfg.custom_instruction = "risky", ""
        if cfg.provider == "demo":
            cfg.model, cfg.base_url, cfg.api_key = "", "", ""
        return cfg

    def _from_environment(self) -> Config:
        provider = _env_provider()
        safety = os.environ.get("CUE_SAFETY", "risky").strip().lower()
        if safety not in SAFETY_LABELS:
            safety = "risky"
        custom = _clean_text(os.environ.get("CUE_CUSTOM_INSTRUCTION", ""), 600)
        if provider == "demo":
            return Config(provider="demo", safety=safety, custom_instruction=custom)
        defaults = PROVIDER_DEFAULTS[provider]
        model = _clean_text(os.environ.get("CUE_MODEL") or defaults["model"], 120)
        base_url = _clean_text(os.environ.get("CUE_BASE_URL") or defaults["base_url"], 400).rstrip("/")
        if provider == "ollama":
            base_url = _strip_v1(base_url)
        return Config(
            provider=provider,
            model=model,
            base_url=base_url,
            api_key="",
            safety=safety,
            custom_instruction=custom,
        )

    def candidate(self, payload: dict[str, Any]) -> Config:
        """Build a config from a settings request without saving it."""
        old = self.load()
        provider = _clean_text(payload.get("provider") or "demo", 20).lower()
        safety, custom = validate_common(
            payload.get("safety") or old.safety,
            payload.get("custom_instruction") if payload.get("custom_instruction") is not None else old.custom_instruction,
        )
        if provider == "demo":
            return Config(provider="demo", safety=safety, custom_instruction=custom)

        defaults = PROVIDER_DEFAULTS[provider] if provider in PROVIDER_DEFAULTS else PROVIDER_DEFAULTS["demo"]
        model, base_url = validate_endpoint(
            provider,
            payload.get("model") if payload.get("model") is not None else defaults["model"],
            payload.get("base_url") if payload.get("base_url") is not None else defaults["base_url"],
        )
        endpoint_changed = (
            old.provider != provider or old.base_url.rstrip("/") != base_url
        )
        if payload.get("clear_key"):
            key = ""
        elif endpoint_changed:
            # Never forward a key that was saved for another server.
            key = ""
        else:
            key = old.api_key
        supplied = payload.get("api_key")
        if isinstance(supplied, str) and supplied.strip():
            key = supplied.strip()[:500]
        return Config(
            provider=provider,
            model=model,
            base_url=base_url,
            api_key=key,
            safety=safety,
            custom_instruction=custom,
        )

    def save(self, cfg: Config) -> Config:
        cfg = self._safe_loaded(cfg)
        self.home.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(asdict(cfg), indent=2), encoding="utf-8")
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass
        return cfg

    def update(self, payload: dict[str, Any]) -> Config:
        return self.save(self.candidate(payload))

    def public(self, cfg: Config) -> dict[str, Any]:
        provider = cfg.provider if cfg.provider in PROVIDER_DEFAULTS else "demo"
        label = PROVIDER_DEFAULTS[provider]["label"]
        model = cfg.model if provider != "demo" else PROVIDER_DEFAULTS["demo"]["model"]
        return {
            "provider": provider,
            "provider_label": label,
            "model": model,
            "base_url": cfg.base_url if provider != "demo" else "",
            "has_key": bool(effective_api_key(cfg)) if provider == "openai" else False,
            "safety": cfg.safety,
            "safety_label": SAFETY_LABELS.get(cfg.safety, SAFETY_LABELS["risky"]),
            "custom_instruction": cfg.custom_instruction,
            "version": __version__,
        }
