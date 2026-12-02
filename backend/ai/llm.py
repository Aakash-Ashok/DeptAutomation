"""Thin wrapper around the LLM API used by all LLM features.

- LLM_PROVIDER picks the backend: "anthropic" (Claude, default) or "gemini"
  (Google AI Studio free tier, for zero-cost prototyping).
- Keys are read from ANTHROPIC_API_KEY / GEMINI_API_KEY in the environment (.env).
- Errors (missing key, rate limits, outages, refusals) become LLMError with a
  user-friendly message and an HTTP status the views pass straight through.
- Server-side refusal fallbacks are enabled by default (LLM_FALLBACKS=0 turns them off).
"""
import json
import logging
import os

from django.conf import settings

logger = logging.getLogger(__name__)

DISCLAIMER = "AI-generated content can be wrong. Check it against your notes and with your teacher."
MAX_INPUT_CHARS = 400_000  # ~100k tokens; larger documents should be split


class LLMError(Exception):
    def __init__(self, message, status=502):
        super().__init__(message)
        self.message = message
        self.status = status


def _provider():
    return (settings.LLM_PROVIDER or "anthropic").lower()


def is_configured():
    if _provider() == "gemini":
        return bool(settings.GEMINI_API_KEY)
    return bool(settings.ANTHROPIC_API_KEY)


def _client():
    if not is_configured():
        raise LLMError("AI features are not configured. Set ANTHROPIC_API_KEY in backend/.env.", status=503)
    import anthropic

    return anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY, max_retries=3, timeout=180)


def _call(system, messages, max_tokens, effort=None, json_schema=None):
    if _provider() == "gemini":
        return _call_gemini(system, messages, max_tokens, effort, json_schema)
    import anthropic

    client = _client()
    output_config = {"effort": effort or settings.LLM_EFFORT}
    if json_schema:
        output_config["format"] = {"type": "json_schema", "schema": json_schema}
    kwargs = {
        "model": settings.LLM_MODEL,
        "max_tokens": max_tokens,
        "system": system,
        "messages": messages,
        "output_config": output_config,
    }
    use_fallbacks = os.getenv("LLM_FALLBACKS", "1") == "1"
    try:
        if use_fallbacks:
            response = client.beta.messages.create(
                betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs
            )
        else:
            response = client.messages.create(**kwargs)
    except anthropic.AuthenticationError:
        raise LLMError("The AI service rejected the API key. Check ANTHROPIC_API_KEY.", status=503)
    except anthropic.RateLimitError:
        raise LLMError("The AI service is busy right now. Please try again in a minute.", status=429)
    except anthropic.BadRequestError as e:
        logger.warning("LLM bad request: %s", e)
        raise LLMError("The AI request was rejected (input may be too large or invalid).", status=400)
    except anthropic.APIStatusError as e:
        logger.warning("LLM API error %s: %s", e.status_code, e)
        raise LLMError("The AI service returned an error. Please try again later.", status=502)
    except anthropic.APIConnectionError:
        raise LLMError("Could not reach the AI service. Check the internet connection.", status=503)

    if response.stop_reason == "refusal":
        raise LLMError("The AI declined to answer this request.", status=422)
    if response.stop_reason == "max_tokens":
        raise LLMError("The AI response was too long and got cut off. Try a smaller request.", status=502)
    text = "".join(b.text for b in response.content if b.type == "text").strip()
    if not text:
        raise LLMError("The AI returned an empty response.", status=502)
    return text


def _call_gemini(system, messages, max_tokens, effort=None, json_schema=None):
    """Google Gemini (free tier in AI Studio) — used for zero-cost prototyping."""
    if not settings.GEMINI_API_KEY:
        raise LLMError("AI features are not configured. Set GEMINI_API_KEY in backend/.env.", status=503)
    from google import genai
    from google.genai import errors, types

    client = genai.Client(
        api_key=settings.GEMINI_API_KEY,
        http_options=types.HttpOptions(timeout=120_000, retry_options=types.HttpRetryOptions(attempts=2)),
    )
    model = settings.GEMINI_MODEL
    effort = effort or settings.LLM_EFFORT
    if model.startswith("gemini-2"):
        thinking = types.ThinkingConfig(thinking_budget={"low": 0, "medium": 2048}.get(effort, 8192))
    else:
        thinking = types.ThinkingConfig(thinking_level={"low": "low", "medium": "medium"}.get(effort, "high"))
    config = types.GenerateContentConfig(
        system_instruction=system,
        max_output_tokens=max_tokens,
        thinking_config=thinking,
    )
    if json_schema:
        config.response_mime_type = "application/json"
        config.response_json_schema = json_schema
    contents = [
        types.Content(role="model" if m["role"] == "assistant" else "user", parts=[types.Part(text=m["content"])])
        for m in messages
    ]
    try:
        response = client.models.generate_content(model=model, contents=contents, config=config)
    except errors.APIError as e:
        logger.warning("Gemini API error %s: %s", e.code, e)
        if e.code in (401, 403):
            raise LLMError("The AI service rejected the API key. Check GEMINI_API_KEY.", status=503)
        if e.code == 429:
            raise LLMError("The free AI quota is used up for now. Please try again in a minute.", status=429)
        if e.code == 400:
            raise LLMError("The AI request was rejected (input may be too large or invalid).", status=400)
        raise LLMError("The AI service returned an error. Please try again later.", status=502)
    except Exception as e:  # network/transport failures (the SDK's HTTP library varies by version)
        logger.warning("Gemini request failed: %r", e)
        raise LLMError("Could not reach the AI service. Check the internet connection.", status=503)

    if response.prompt_feedback and response.prompt_feedback.block_reason:
        raise LLMError("The AI declined to answer this request.", status=422)
    finish = str(response.candidates[0].finish_reason) if response.candidates else ""
    if "MAX_TOKENS" in finish:
        raise LLMError("The AI response was too long and got cut off. Try a smaller request.", status=502)
    if any(r in finish for r in ("SAFETY", "PROHIBITED", "BLOCKLIST", "RECITATION")):
        raise LLMError("The AI declined to answer this request.", status=422)
    text = (response.text or "").strip()
    if not text:
        raise LLMError("The AI returned an empty response.", status=502)
    return text


def generate_text(system, prompt=None, messages=None, max_tokens=8000, effort=None):
    messages = messages or [{"role": "user", "content": prompt}]
    return _call(system, messages, max_tokens, effort=effort)


def generate_json(system, prompt, schema, max_tokens=16000, effort=None):
    text = _call(system, [{"role": "user", "content": prompt}], max_tokens, effort=effort, json_schema=schema)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        raise LLMError("The AI returned malformed data. Please try again.", status=502)


def check_size(text, what="document"):
    if len(text) > MAX_INPUT_CHARS:
        raise LLMError(f"This {what} is too long for the AI ({len(text):,} characters). Split it into smaller files.", status=400)
    return text
