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
    # Streaming: the answer arrives piece by piece, so a long answer never sits behind one silent
    # connection that a proxy or the server gives up on. Only the joined text is used.
    body = json.dumps({"model": model, "messages": messages, "stream": True}).encode("utf-8")
    request = urllib.request.Request(cfg["base_url"] + "/chat/completions", data=body, headers=headers, method="POST")
    data = None
    try:
        with urllib.request.urlopen(request, timeout=900) as response:
            if "text/event-stream" in (response.headers.get("Content-Type") or ""):
                text = _read_stream(response)
            else:  # a server that ignores "stream" and answers in one piece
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
    if data is not None:
        try:
            text = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise LLMError("local", "The model server sent an answer in an unexpected shape.", 502)
    if not isinstance(text, str) or not text.strip():
        raise LLMError("local", "The model returned an empty answer.", 502)
    return text


def _read_stream(response) -> str:
    """Join the text pieces of a server-sent-events answer."""
    parts = []
    for raw in response:
        line = raw.decode("utf-8", "replace").strip()
        if not line.startswith("data:"):
            continue  # blank separators and keep-alive comments
        payload = line[5:].strip()
        if payload == "[DONE]":
            break
        try:
            event = json.loads(payload)
        except ValueError:
            continue
        if isinstance(event, dict) and event.get("error"):
            err = event["error"]
            raise LLMError("local", "The model server reported an error: "
                           + str(err.get("message") if isinstance(err, dict) else err), 502)
        try:
            piece = event["choices"][0]["delta"].get("content")
        except (KeyError, IndexError, TypeError, AttributeError):
            piece = None
        if isinstance(piece, str):
            parts.append(piece)
        elif isinstance(piece, list):  # some servers send content as typed blocks
            parts.extend(b.get("text", "") for b in piece if isinstance(b, dict) and b.get("type") == "text")
    return "".join(parts)
