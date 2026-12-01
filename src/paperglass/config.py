"""Settings: a JSON file in the Paperglass home folder, overridden by environment variables."""

from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path

DEFAULTS = {
    "provider": "",  # "claude" or "openai" (any OpenAI-compatible server); "" = detect
    "api_key": "",
    "base_url": "",  # openai provider only, e.g. http://localhost:11434/v1
    "model": "",
    "voice_key": "",  # ElevenLabs API key
    "voice": "Rowan",  # ElevenLabs voice name or voice id
    "voice_model": "eleven_multilingual_v2",
}
SECRET = ("api_key", "voice_key")


def home() -> Path:
    path = Path(os.environ.get("PAPERGLASS_HOME") or Path.home() / ".paperglass")
    path.mkdir(parents=True, exist_ok=True)
    return path


def _file() -> Path:
    return home() / "config.json"


def stored() -> dict:
    try:
        data = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    return {k: str(data.get(k, v) or "") if k != "voice" else str(data.get(k) or v) for k, v in DEFAULTS.items()}


def save(changes: dict) -> dict:
    cfg = stored()
    for key, value in changes.items():
        if key not in DEFAULTS or not isinstance(value, str):
            continue
        if key in SECRET and not value.strip():
            continue  # an empty secret means "keep what is there"
        cfg[key] = value.strip()
    path = _file()
    path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    try:
        path.chmod(0o600)
    except OSError:
        pass
    return cfg


def claude_sdk_installed() -> bool:
    return importlib.util.find_spec("anthropic") is not None


def _claude_env() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))


def load() -> dict:
    """Stored settings with environment variables applied on top."""
    cfg = stored()
    env = os.environ
    cfg["provider"] = env.get("PAPERGLASS_PROVIDER", cfg["provider"]).strip().lower()
    cfg["model"] = env.get("PAPERGLASS_MODEL", cfg["model"]).strip()
    cfg["voice"] = env.get("PAPERGLASS_VOICE", cfg["voice"]).strip() or DEFAULTS["voice"]
    cfg["voice_key"] = env.get("ELEVENLABS_API_KEY", cfg["voice_key"]).strip()
    if not cfg["provider"]:
        if claude_sdk_installed() and (_claude_env() or cfg["api_key"].startswith("sk-ant-")):
            cfg["provider"] = "claude"
        elif env.get("OPENAI_API_KEY") or cfg["api_key"] or cfg["base_url"]:
            cfg["provider"] = "openai"
    if cfg["provider"] == "openai":
        cfg["api_key"] = cfg["api_key"] or env.get("OPENAI_API_KEY", "")
        cfg["base_url"] = (cfg["base_url"] or env.get("OPENAI_BASE_URL", "") or "https://api.openai.com/v1").rstrip("/")
    return cfg


def has_llm(cfg: dict) -> bool:
    if cfg["provider"] == "claude":
        # The SDK also finds credentials on its own (environment, `ant auth login` profile).
        return claude_sdk_installed()
    if cfg["provider"] == "openai":
        local = "localhost" in cfg["base_url"] or "127.0.0.1" in cfg["base_url"]
        return bool(cfg["model"]) and (bool(cfg["api_key"]) or local)
    return False


def has_voice(cfg: dict) -> bool:
    return bool(cfg["voice_key"])


def public(cfg: dict) -> dict:
    """What the settings screen may see: never the secrets themselves."""
    return {
        "provider": cfg["provider"],
        "model": cfg["model"],
        "base_url": cfg["base_url"] if cfg["provider"] == "openai" else "",
        "voice": cfg["voice"],
        "has_key": bool(cfg["api_key"]) or (cfg["provider"] == "claude" and _claude_env()),
        "has_voice_key": bool(cfg["voice_key"]),
        "claude_sdk": claude_sdk_installed(),
        "home": str(home()),
    }
