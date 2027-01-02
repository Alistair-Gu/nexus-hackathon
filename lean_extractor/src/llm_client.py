"""Shared stdlib-only LLM client for Phase 1, 2, and 3 modules.

Supports:
  - Google Gemini (`GEMINI_API_KEY`, default model `gemini-3.1-flash-lite`)
  - OpenAI-compatible HTTP APIs (`OPENAI_BASE_URL`, `OPENAI_MODEL`, optional `OPENAI_API_KEY`)
  - Offline mode (`none`)
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from urllib.parse import urlparse
from typing import Any, Callable


class LLMError(RuntimeError):
    """Raised when an LLM call fails or returns invalid structured output."""


class LLMNotConfiguredError(LLMError):
    """Raised when no LLM backend is configured or `backend='none'`."""


def _post_json(
    url: str,
    headers: dict[str, str],
    body: dict[str, Any],
    timeout: int = 60,
) -> dict[str, Any]:
    data = json.dumps(body).encode("utf-8")
    merged_headers = {"User-Agent": "lean-proof-translator/1.0", **headers}
    req = urllib.request.Request(url, data=data, headers=merged_headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            detail = exc.read().decode("utf-8", errors="replace").strip()
        except Exception:
            detail = ""
        host = urlparse(url).netloc or url
        suffix = f" Provider response: {detail[:500]}" if detail else ""
        raise urllib.error.HTTPError(
            exc.url,
            exc.code,
            f"HTTP {exc.code} from {host}.{suffix}",
            exc.headers,
            exc.fp,
        ) from exc


def choose_backend(requested: str = "auto") -> str:
    """Resolve `auto` to `gemini`, `openai`, or `none` based on env vars."""
    if requested != "auto":
        return requested
    if os.environ.get("GEMINI_API_KEY", "").strip():
        return "gemini"
    if (
        os.environ.get("OPENAI_API_KEY", "").strip()
        or os.environ.get("OPENAI_BASE_URL", "").strip()
    ):
        return "openai"
    return "none"


def call_openai_compat(
    system_prompt: str,
    user_prompt: str,
    model: str | None = None,
    timeout: int = 60,
    temperature: float = 0.1,
) -> str:
    """Call an OpenAI-compatible `/chat/completions` endpoint."""
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if api_key.lower().startswith("bearer "):
        api_key = api_key[7:].strip()
    base_url = (
        os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")
        .strip()
        .rstrip("/")
    )
    chosen_model = model or os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
    payload = {
        "model": chosen_model,
        "temperature": temperature,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    resp = _post_json(
        f"{base_url}/chat/completions",
        headers=headers,
        body=payload,
        timeout=timeout,
    )
    return str(resp["choices"][0]["message"]["content"])


def call_gemini(
    system_prompt: str,
    user_prompt: str,
    model: str | None = None,
    json_mode: bool = True,
    timeout: int = 60,
    temperature: float = 0.1,
) -> str:
    """Call Google Gemini's `generateContent` REST endpoint."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise LLMNotConfiguredError("GEMINI_API_KEY is not set.")
    chosen_model = model or os.environ.get("GEMINI_MODEL", "gemini-3.1-flash-lite")
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{chosen_model}:generateContent"
    )
    gen_config: dict[str, Any] = {"temperature": temperature}
    if json_mode:
        gen_config["responseMimeType"] = "application/json"
    payload = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": gen_config,
    }
    resp = _post_json(
        url,
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        },
        body=payload,
        timeout=timeout,
    )
    return str(resp["candidates"][0]["content"]["parts"][0]["text"])


def parse_llm_json(raw_text: str) -> dict[str, Any]:
    """Strip optional markdown code fences and parse a JSON object."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    data = json.loads(cleaned)
    if not isinstance(data, dict):
        raise ValueError("LLM output must be a JSON object.")
    return data


def call_llm_text(
    system_prompt: str,
    user_prompt: str,
    backend: str = "auto",
    model: str | None = None,
    json_mode: bool = False,
    timeout: int = 60,
    temperature: float = 0.1,
) -> str:
    """Dispatch a prompt to the selected LLM backend and return raw text."""
    chosen = choose_backend(backend)
    if chosen == "none":
        raise LLMNotConfiguredError(
            "No LLM backend configured (set GEMINI_API_KEY or OPENAI_API_KEY / OPENAI_BASE_URL)."
        )
    if chosen == "gemini":
        return call_gemini(
            system_prompt,
            user_prompt,
            model=model,
            json_mode=json_mode,
            timeout=timeout,
            temperature=temperature,
        )
    if chosen == "openai":
        return call_openai_compat(
            system_prompt,
            user_prompt,
            model=model,
            timeout=timeout,
            temperature=temperature,
        )
    raise LLMError(f"Unsupported LLM backend: {chosen!r}")


def call_llm_json(
    system_prompt: str,
    user_prompt: str,
    backend: str = "auto",
    model: str | None = None,
    schema_validator: Callable[[dict[str, Any]], str | None] | None = None,
    max_retries: int = 1,
    timeout: int = 60,
    temperature: float = 0.1,
) -> dict[str, Any]:
    """Call an LLM expecting a JSON object, retrying with feedback on errors.

    `schema_validator` should return `None` when valid or a concise error string
    describing what to fix on retry.
    """
    chosen = choose_backend(backend)
    if chosen == "none":
        raise LLMNotConfiguredError(
            "No LLM backend configured (set GEMINI_API_KEY or OPENAI_API_KEY / OPENAI_BASE_URL)."
        )

    last_error = ""
    current_prompt = user_prompt
    for attempt in range(max_retries + 1):
        try:
            raw_reply = call_llm_text(
                system_prompt,
                current_prompt,
                backend=chosen,
                model=model,
                json_mode=True,
                timeout=timeout,
                temperature=temperature,
            )
            parsed = parse_llm_json(raw_reply)
        except (urllib.error.URLError, KeyError, ValueError, json.JSONDecodeError) as exc:
            last_error = f"Attempt {attempt + 1} failed to produce valid JSON: {exc}"
            current_prompt = (
                f"{user_prompt}\n\n"
                f"Return ONLY a valid JSON object. Previous error: {exc}"
            )
            continue

        if schema_validator is not None:
            validation_error = schema_validator(parsed)
            if validation_error is not None:
                last_error = f"Attempt {attempt + 1} failed schema check: {validation_error}"
                current_prompt = (
                    f"{user_prompt}\n\n"
                    f"Fix the following JSON schema error and return ONLY valid JSON:\n"
                    f"{validation_error}"
                )
                continue

        return parsed

    raise LLMError(last_error or "LLM call failed without details.")
