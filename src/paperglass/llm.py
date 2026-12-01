"""One entry point for every model provider, plus tolerant JSON reading."""

from __future__ import annotations

import json
import re


class LLMError(Exception):
    def __init__(self, code: str, message: str, status: int = 502):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def complete(cfg: dict, messages: list[dict], tier: str = "default") -> str:
    """Send a conversation to the configured provider and return the answer text."""
    provider = cfg.get("provider")
    if provider == "claude":
        from .providers import claude

        return claude.complete(cfg, messages, tier)
    if provider == "openai":
        from .providers import openai_compat

        return openai_compat.complete(cfg, messages, tier)
    raise LLMError("local", "No model is set up yet. Open Settings and choose one.", 400)


def normalise(value) -> list[dict]:
    """Accept a prompt string or a list of {role, content} turns."""
    if isinstance(value, str):
        value = [{"role": "user", "content": value}]
    if not isinstance(value, list) or not value:
        raise LLMError("local", "Empty request.", 400)
    out: list[dict] = []
    for turn in value:
        role = turn.get("role") if isinstance(turn, dict) else None
        content = turn.get("content") if isinstance(turn, dict) else None
        if role not in ("user", "assistant") or not isinstance(content, str) or not content.strip():
            raise LLMError("local", "Malformed request.", 400)
        if out and out[-1]["role"] == role:
            out[-1]["content"] += "\n\n" + content
        else:
            out.append({"role": role, "content": content})
    if out[-1]["role"] != "user":
        raise LLMError("local", "The last turn must be the user's.", 400)
    return out


_FENCE = re.compile(r"^\s*```[a-zA-Z]*\s*\n(.*?)\n?```\s*$", re.S)
# An escaped backslash (kept), a LaTeX command that happens to start with a valid
# JSON escape such as \frac or \theta, or a backslash that is no JSON escape at all.
_BAD_ESCAPE = re.compile(r'\\\\|\\([bfrt])(?=[a-zA-Z])|\\(?!["\\/bfnrtu])')


def _repair(match: "re.Match") -> str:
    if match.group(0) == "\\\\":
        return match.group(0)
    return "\\\\" + (match.group(1) or "")


def _decode(text: str):
    decoder = json.JSONDecoder()
    starts = sorted(i for i in (text.find("{"), text.find("[")) if i >= 0)
    for start in [0] + starts:
        try:
            value, _ = decoder.raw_decode(text[start:].lstrip())
            return value
        except ValueError:
            continue
    raise ValueError("no JSON found")


def extract_json(text: str):
    """Read the JSON value a model wrote, forgiving code fences and LaTeX backslashes."""
    fenced = _FENCE.match(text)
    if fenced:
        text = fenced.group(1)
    try:
        return _decode(text)
    except ValueError:
        # Models often write LaTeX such as \pi inside JSON strings, which is not valid JSON.
        return _decode(_BAD_ESCAPE.sub(_repair, text))
