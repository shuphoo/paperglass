"""Claude through the official Anthropic SDK (install with `pip install "paperglass[claude]"`)."""

from __future__ import annotations

import anthropic

from ..llm import LLMError

DEFAULT_MODEL = "claude-opus-5-5"
EFFORT = {"quick": "low", "default": "medium", "complex": "high"}
# Models that accept the server-side refusal fallback.
FALLBACK_MODELS = {"claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5", "claude-fable-5-2", "claude-fable-5-1"}
FALLBACK_BETA = "server-side-fallback-2026-07-01"


def complete(cfg: dict, messages: list[dict], tier: str = "default") -> str:
    key = cfg.get("api_key") or None
    # With no key in Settings the SDK finds credentials itself (environment or an `ant auth login` profile).
    client = anthropic.Anthropic(api_key=key) if key else anthropic.Anthropic()
    model = cfg.get("model") or DEFAULT_MODEL
    request = dict(
        model=model,
        max_tokens=64000,
        thinking={"type": "adaptive"},
        output_config={"effort": EFFORT.get(tier, "medium")},
        messages=messages,
    )
    try:
        # Streaming keeps long answers clear of HTTP timeouts; only the final message is used.
        if model in FALLBACK_MODELS:
            manager = client.beta.messages.stream(betas=[FALLBACK_BETA], fallbacks="default", **request)
        else:
            manager = client.messages.stream(**request)
        with manager as stream:
            message = stream.get_final_message()
    except anthropic.AuthenticationError:
        raise LLMError("local", "Claude rejected the API key. Check it in Settings.", 401)
    except anthropic.PermissionDeniedError:
        raise LLMError("local", "This API key may not use that model.", 403)
    except anthropic.NotFoundError:
        raise LLMError("local", f"Claude does not know the model \"{model}\". Check it in Settings.", 404)
    except anthropic.RateLimitError:
        raise LLMError("rate_limited", "Claude's rate limit was reached. Wait a moment and retry.", 429)
    except anthropic.BadRequestError as err:
        raise LLMError("local", f"Claude refused the request: {err.message}", 400)
    except anthropic.APIStatusError as err:
        raise LLMError("local", f"Claude returned an error ({err.status_code}). Retry in a moment.", 502)
    except anthropic.APIConnectionError:
        raise LLMError("local", "Could not reach Claude. Check your internet connection.", 502)
    except anthropic.AnthropicError as err:
        # Raised, for example, when no credentials can be found at all.
        raise LLMError("local", f"Claude is not set up: {err}", 400)

    if message.stop_reason == "refusal":
        raise LLMError("refused", "The model declined this request.", 422)
    return "".join(block.text for block in message.content if block.type == "text")
