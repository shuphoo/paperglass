"""Any server that speaks the OpenAI chat-completions format (OpenAI, Ollama, LM Studio, OpenRouter...).

Uses only the standard library, so Paperglass has no required dependencies.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request

from ..llm import LLMError


def complete(cfg: dict, messages: list[dict], tier: str = "default") -> str:
    model = cfg.get("model")
    if not model:
        raise LLMError("local", "Choose a model name in Settings.", 400)
    headers = {"Content-Type": "application/json"}
    if cfg.get("api_key"):
        headers["Authorization"] = "Bearer " + cfg["api_key"]
    body = json.dumps({"model": model, "messages": messages}).encode("utf-8")
    request = urllib.request.Request(cfg["base_url"] + "/chat/completions", data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=900) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        detail = ""
        try:
            detail = json.loads(err.read().decode("utf-8")).get("error", {}).get("message", "")
        except Exception:
            pass
        if err.code == 401:
            raise LLMError("local", "The model server rejected the API key. Check it in Settings.", 401)
        if err.code == 429:
            raise LLMError("rate_limited", "The model server's rate limit was reached. Wait a moment and retry.", 429)
        raise LLMError("local", f"The model server returned an error ({err.code}). {detail}".strip(), 502)
    except (urllib.error.URLError, TimeoutError, OSError) as err:
        raise LLMError("local", f"Could not reach the model server at {cfg['base_url']} ({err}).", 502)
    except ValueError:
        raise LLMError("local", "The model server sent an answer that is not JSON.", 502)
    try:
        text = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise LLMError("local", "The model server sent an answer in an unexpected shape.", 502)
    if not isinstance(text, str) or not text.strip():
        raise LLMError("local", "The model returned an empty answer.", 502)
    return text
