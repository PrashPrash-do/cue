"""Model providers: Ollama on this computer, or any OpenAI-compatible server."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

import httpx

from .config import Config, effective_api_key
from .prompts import build_system_prompt, build_user_prompt

DEFAULT_OLLAMA_URL = "http://localhost:11434"
DEFAULT_OPENAI_URL = "https://api.openai.com/v1"


class ProviderError(RuntimeError):
    def __init__(self, message: str, hint: str = "") -> None:
        super().__init__(message)
        self.message = message
        self.hint = hint


def _ollama_root(base_url: str) -> str:
    clean = (base_url or DEFAULT_OLLAMA_URL).rstrip("/")
    if clean.endswith("/v1"):
        clean = clean[:-3].rstrip("/")
    return clean


def _openai_root(base_url: str) -> str:
    clean = (base_url or DEFAULT_OPENAI_URL).rstrip("/")
    if clean.endswith("/chat/completions"):
        clean = clean[: -len("/chat/completions")].rstrip("/")
    return clean


def _redact(text: str, key: str = "") -> str:
    clean = str(text or "")
    if key:
        clean = clean.replace(key, "[redacted]")
    clean = re.sub(r"sk-[A-Za-z0-9_\-]{8,}", "[redacted]", clean)
    return clean.strip()


def _short_error(resp: httpx.Response, key: str = "") -> str:
    message = ""
    try:
        data = resp.json()
        if isinstance(data, dict):
            err = data.get("error")
            if isinstance(err, dict):
                message = str(err.get("message") or err.get("code") or "")
            elif err:
                message = str(err)
            if not message:
                message = str(data.get("message") or data.get("detail") or "")
    except ValueError:
        pass
    if not message:
        message = resp.text or ""
    message = _redact(message, key)
    return message[:260]


def _model_present(tags: list[str], model: str) -> bool:
    wanted = (model or "").strip().lower()
    if not wanted:
        return False
    for tag in tags:
        name = str(tag).strip().lower()
        if name == wanted:
            return True
        if ":" not in wanted and name.split(":")[0] == wanted:
            return True
    return False


async def _ollama_tags(cfg: Config) -> list[str]:
    root = _ollama_root(cfg.base_url)
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(3.0, connect=2.0)) as client:
            resp = await client.get(f"{root}/api/tags")
    except httpx.ConnectError as exc:
        raise ProviderError(
            "Ollama is not running on this computer.",
            f"Open the Ollama app, or run “ollama serve”, then check again. Address: {root}",
        ) from exc
    except httpx.TimeoutException as exc:
        raise ProviderError(
            "Ollama took too long to answer.",
            f"Check that {root} is the right address.",
        ) from exc
    except httpx.RequestError as exc:
        raise ProviderError(
            "Cue could not reach Ollama.",
            f"Check the server address in Settings: {root}",
        ) from exc
    if resp.status_code >= 400:
        raise ProviderError(
            "Ollama returned an error.",
            _short_error(resp) or f"Check that {root} is an Ollama server.",
        )
    try:
        data = resp.json()
        models = data.get("models", []) if isinstance(data, dict) else []
        return [str(item.get("name") or item.get("model") or "") for item in models if isinstance(item, dict)]
    except ValueError as exc:
        raise ProviderError("Ollama sent an answer that Cue could not read.") from exc


async def provider_status(cfg: Config) -> dict[str, Any]:
    """Return readiness information for the UI. Never includes secrets."""
    provider = cfg.provider if cfg.provider in ("demo", "ollama", "openai") else "demo"
    if provider == "demo":
        return {
            "ready": True,
            "detail": "Practice desktop ready. No model needed.",
            "hint": "",
            "local": True,
        }
    if provider == "ollama":
        try:
            tags = await _ollama_tags(cfg)
        except ProviderError as exc:
            return {
                "ready": False,
                "detail": exc.message,
                "hint": exc.hint,
                "local": True,
            }
        if _model_present(tags, cfg.model):
            return {
                "ready": True,
                "detail": f"Ollama is ready with {cfg.model}.",
                "hint": "Model calls stay on this computer.",
                "local": True,
            }
        return {
            "ready": False,
            "detail": f"Ollama is running, but {cfg.model} is not installed.",
            "hint": f"Run this in a terminal: ollama pull {cfg.model}",
            "local": True,
        }

    key = effective_api_key(cfg)
    if not key:
        return {
            "ready": False,
            "detail": "Add an API key to use this cloud model.",
            "hint": "Open Settings and paste a key. Cue keeps it in your local config file and never shows it again.",
            "local": False,
        }
    host = urlparse(cfg.base_url).hostname or cfg.base_url
    return {
        "ready": True,
        "detail": f"Cloud model via {host}.",
        "hint": "Screenshots and task text go to this server.",
        "local": False,
    }


async def test_provider(cfg: Config) -> dict[str, Any]:
    """Check a candidate config. Returns {ok, detail, hint}."""
    provider = cfg.provider
    if provider == "demo":
        return {"ok": True, "detail": "Demo mode is ready. It needs no model.", "hint": ""}

    if provider == "ollama":
        try:
            tags = await _ollama_tags(cfg)
        except ProviderError as exc:
            return {"ok": False, "detail": exc.message, "hint": exc.hint}
        if not _model_present(tags, cfg.model):
            return {
                "ok": False,
                "detail": f"Ollama is running, but {cfg.model} is not installed.",
                "hint": f"Run: ollama pull {cfg.model}",
            }
        return {
            "ok": True,
            "detail": f"Ollama is running and {cfg.model} is installed.",
            "hint": "Tip: keep tasks short and use a model with image input.",
        }

    key = effective_api_key(cfg)
    if not key:
        return {"ok": False, "detail": "Enter an API key for this cloud model.", "hint": ""}
    try:
        await _openai_chat(
            cfg,
            [{"role": "user", "content": "Reply with OK."}],
            max_tokens=32,
            json_mode=False,
            timeout=25.0,
        )
    except ProviderError as exc:
        return {"ok": False, "detail": exc.message, "hint": exc.hint}
    return {
        "ok": True,
        "detail": f"Connected to {cfg.model}.",
        "hint": "Use a model that can read images. Screenshots will go to this server.",
    }


async def _openai_chat(
    cfg: Config,
    messages: list[dict[str, Any]],
    max_tokens: int,
    json_mode: bool,
    timeout: float,
) -> str:
    root = _openai_root(cfg.base_url)
    key = effective_api_key(cfg)
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    payload: dict[str, Any] = {
        "model": cfg.model,
        "messages": messages,
        "max_tokens": max_tokens,
        "stream": False,
    }
    if json_mode:
        payload["temperature"] = 0.1
        payload["response_format"] = {"type": "json_object"}

    async with httpx.AsyncClient(timeout=httpx.Timeout(timeout, connect=6.0)) as client:
        resp: httpx.Response | None = None
        for _ in range(5):
            try:
                resp = await client.post(f"{root}/chat/completions", headers=headers, json=payload)
            except httpx.ConnectError as exc:
                raise ProviderError(
                    "Cue could not reach the model server.",
                    f"Check that {root} is running and the address in Settings is correct.",
                ) from exc
            except httpx.TimeoutException as exc:
                raise ProviderError(
                    "The model server took too long to answer.",
                    "Try again, or use a smaller model or shorter task.",
                ) from exc
            except httpx.RequestError as exc:
                raise ProviderError(
                    "Cue could not connect to the model server.",
                    f"Check the address in Settings: {root}",
                ) from exc

            if resp.status_code == 400:
                lower = resp.text.lower()
                changed = False
                if "temperature" in lower and "temperature" in payload:
                    payload.pop("temperature", None)
                    changed = True
                if "max_tokens" in lower and "max_tokens" in payload:
                    payload["max_completion_tokens"] = payload.pop("max_tokens")
                    changed = True
                if "response_format" in lower and "response_format" in payload:
                    payload.pop("response_format", None)
                    changed = True
                if changed:
                    continue
            break

    if resp is None:  # pragma: no cover - loop always assigns or raises
        raise ProviderError("The model server did not answer.")
    if resp.status_code >= 400:
        status = resp.status_code
        detail = _short_error(resp, key)
        if status in (401, 403):
            raise ProviderError(
                "The model server rejected the API key.",
                "Open Settings and check the key. Also check that the key belongs to this server.",
            )
        if status == 404:
            raise ProviderError(
                "The model or endpoint was not found.",
                f"Check the model ID “{cfg.model}” and the server address in Settings."
                + (f" Server said: {detail}" if detail else ""),
            )
        if status == 429:
            raise ProviderError(
                "The model server is rate-limiting requests.",
                "Wait a moment and try again, or check your provider plan.",
            )
        if status == 400:
            hint = "Check that this model accepts image input. If the error mentions context, start a new task or use a larger-context model."
            lower = detail.lower()
            if "does not exist" in lower or "not found" in lower or "unknown model" in lower:
                hint = f"Check the model ID “{cfg.model}” in Settings."
            raise ProviderError(
                "The model server rejected the request." + (f" {detail}" if detail else ""),
                hint,
            )
        raise ProviderError(
            f"The model server returned an error ({status})." + (f" {detail}" if detail else ""),
            "Try again. If it keeps failing, check the server logs or switch models in Settings.",
        )

    try:
        data = resp.json()
        message = data["choices"][0]["message"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise ProviderError(
            "The model server sent an answer Cue could not read.",
            "Check that the server uses the OpenAI-compatible Chat Completions format.",
        ) from exc
    content = message.get("content")
    if isinstance(content, list):
        content = "".join(str(part.get("text", "")) for part in content if isinstance(part, dict))
    if isinstance(content, str):
        return content
    if content is None:
        refusal = message.get("refusal")
        if refusal:
            raise ProviderError("The model refused this request.", str(refusal)[:240])
        return ""
    return str(content)


class ModelProvider:
    """Small wrapper that picks the right request format for the config."""

    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg

    async def decide(
        self,
        mode: str,
        task: str,
        image_b64: str,
        history: list[dict[str, Any]],
        custom_instruction: str,
        step: int,
        max_steps: int,
    ) -> dict[str, Any]:
        system = build_system_prompt(mode, custom_instruction)
        user = build_user_prompt(task, mode, step, max_steps, history)
        if self.cfg.provider == "ollama":
            return await self._decide_ollama(system, user, image_b64)
        return await self._decide_openai(system, user, image_b64)

    async def _decide_ollama(self, system: str, user: str, image_b64: str) -> dict[str, Any]:
        root = _ollama_root(self.cfg.base_url)
        payload = {
            "model": self.cfg.model,
            "stream": False,
            "format": "json",
            "keep_alive": "10m",
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user, "images": [image_b64]},
            ],
            "options": {
                "temperature": 0.1,
                "num_ctx": 8192,
                "num_predict": 450,
            },
        }
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(180.0, connect=6.0)) as client:
                resp = await client.post(f"{root}/api/chat", json=payload)
        except httpx.ConnectError as exc:
            raise ProviderError(
                "Ollama is not running on this computer.",
                f"Open the Ollama app and try again. Address: {root}",
            ) from exc
        except httpx.TimeoutException as exc:
            raise ProviderError(
                "The local model took too long to answer.",
                "Try a smaller model such as qwen3-vl:4b, close other heavy apps, or use a shorter task.",
            ) from exc
        except httpx.RequestError as exc:
            raise ProviderError(
                "Cue lost its connection to Ollama.",
                f"Check that Ollama is still running at {root}.",
            ) from exc

        if resp.status_code >= 400:
            detail = _short_error(resp)
            lower = detail.lower()
            if resp.status_code == 404 or ("not found" in lower and "model" in lower):
                raise ProviderError(
                    f"The local model “{self.cfg.model}” is not installed.",
                    f"Run this in a terminal: ollama pull {self.cfg.model}",
                )
            if "context" in lower and ("length" in lower or "exceed" in lower):
                raise ProviderError(
                    "The screenshot and task are too large for this model's context window.",
                    "Start a new task, use a shorter instruction, or try a model with more context.",
                )
            raise ProviderError(
                f"Ollama returned an error ({resp.status_code})." + (f" {detail}" if detail else ""),
                "Try again, or pull a newer vision model in Ollama.",
            )
        try:
            data = resp.json()
            content = data["message"]["content"]
        except (ValueError, KeyError, TypeError) as exc:
            raise ProviderError(
                "Ollama sent an answer Cue could not read.",
                "Make sure Ollama is up to date and the model is a vision model such as qwen3-vl.",
            ) from exc
        if isinstance(content, list):
            content = "".join(str(part.get("text", "")) for part in content if isinstance(part, dict))
        if not isinstance(content, str) or not content.strip():
            raise ProviderError(
                "The local model returned an empty reply.",
                "Try again, or use a stronger vision model in Settings.",
            )
        return {"_raw": content}

    async def _decide_openai(self, system: str, user: str, image_b64: str) -> dict[str, Any]:
        messages = [
            {"role": "system", "content": system},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": user},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/jpeg;base64,{image_b64}"},
                    },
                ],
            },
        ]
        content = await _openai_chat(
            self.cfg,
            messages,
            max_tokens=500,
            json_mode=True,
            timeout=150.0,
        )
        if not content.strip():
            raise ProviderError(
                "The model returned an empty reply.",
                "Try again, or switch to a different vision model in Settings.",
            )
        return {"_raw": content}
