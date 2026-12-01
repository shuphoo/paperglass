"""Narration audio from ElevenLabs, cached on disk so a line is paid for once."""

from __future__ import annotations

import hashlib
import json
import urllib.error
import urllib.parse
import urllib.request

from . import config
from .llm import LLMError

API = "https://api.elevenlabs.io/v1"


def _call(cfg: dict, path: str, body: dict | None = None, accept: str = "application/json") -> bytes:
    headers = {"xi-api-key": cfg["voice_key"], "Accept": accept}
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode("utf-8")
    request = urllib.request.Request(API + path, data=data, headers=headers, method="POST" if data else "GET")
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return response.read()
    except urllib.error.HTTPError as err:
        detail = ""
        try:
            payload = json.loads(err.read().decode("utf-8")).get("detail", "")
            detail = payload.get("message", "") if isinstance(payload, dict) else str(payload)
        except Exception:
            pass
        if err.code == 401:
            raise LLMError("local", "ElevenLabs rejected the API key. " + detail, 401)
        raise LLMError("local", f"ElevenLabs returned an error ({err.code}). {detail}".strip(), 502)
    except (urllib.error.URLError, TimeoutError, OSError) as err:
        raise LLMError("local", f"Could not reach ElevenLabs ({err}).", 502)


def check(cfg: dict) -> str:
    """Why the account's voices cannot be listed, in words for the window; "" when all is well."""
    try:
        listed = json.loads(_call(cfg, "/voices").decode("utf-8")).get("voices", [])
    except LLMError as err:
        if "voices_read" in err.message:
            return ("Your ElevenLabs key is not allowed to list voices. On elevenlabs.io, edit the key and either "
                    "switch Restrict Key off or set Voices to Read, then reload this window.")
        return err.message
    except ValueError:
        return "ElevenLabs sent an answer Paperglass could not read."
    want = cfg["voice"].strip().lower()
    names = [str(v.get("name") or "") for v in listed]
    if want and not any(n.lower() == want or n.lower().startswith(want) for n in names):
        return (f"Your ElevenLabs account has no voice called \"{cfg['voice']}\". Add it to My Voices there, "
                "or change the voice name in Settings. Voices found: " + (", ".join(names[:8]) or "none") + ".")
    return ""


def voices(cfg: dict) -> list[dict]:
    """Voices in the account, with the preferred one (Settings -> Voice) first."""
    want = cfg["voice"].strip()
    try:
        listed = json.loads(_call(cfg, "/voices").decode("utf-8")).get("voices", [])
        found = [{"id": v["voice_id"], "name": v.get("name") or v["voice_id"]} for v in listed if v.get("voice_id")]
    except (LLMError, ValueError, KeyError, TypeError):
        found = []
    first = [v for v in found if want.lower() in (v["name"].lower(), v["id"].lower()) or v["name"].lower().startswith(want.lower())]
    if not first and want and " " not in want and len(want) >= 16:
        first = [{"id": want, "name": want}]  # looks like a raw voice id
    rest = [v for v in found if v not in first]
    return (first + rest)[:12]


def speak(cfg: dict, text: str, voice_id: str) -> bytes:
    text = text.strip()
    if not text or len(text) > 2500:
        raise LLMError("local", "Nothing to say, or the line is too long.", 400)
    if not voice_id.isalnum():
        raise LLMError("local", "Unknown voice.", 400)
    folder = config.home() / "audio"
    folder.mkdir(exist_ok=True)
    name = hashlib.sha256("|".join((voice_id, cfg["voice_model"], text)).encode("utf-8")).hexdigest()[:32]
    cached = folder / (name + ".mp3")
    if cached.exists():
        return cached.read_bytes()
    path = "/text-to-speech/" + urllib.parse.quote(voice_id) + "?output_format=mp3_44100_128"
    audio = _call(cfg, path, {"text": text, "model_id": cfg["voice_model"]}, accept="audio/mpeg")
    cached.write_bytes(audio)
    return audio
