"""Talk to whichever AI provider the user brought a key for.

Anthropic goes through its own SDK. Everything else (OpenAI, Gemini,
OpenRouter, Ollama, Groq, LM Studio, ...) goes through the OpenAI SDK,
since they all speak the OpenAI Chat Completions protocol.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class ProviderInfo:
    id: str
    name: str
    default_model: Optional[str]
    base_url: Optional[str]
    env_vars: tuple[str, ...]
    key_prefixes: tuple[str, ...]
    key_url: Optional[str] = None


PROVIDERS: dict[str, ProviderInfo] = {
    p.id: p
    for p in [
        ProviderInfo(
            id="anthropic",
            name="Anthropic (Claude)",
            default_model="claude-opus-5-5",
            base_url=None,
            env_vars=("ANTHROPIC_API_KEY",),
            key_prefixes=("sk-ant-",),
            key_url="https://console.anthropic.com/settings/keys",
        ),
        ProviderInfo(
            id="openrouter",
            name="OpenRouter",
            default_model="openrouter/auto",
            base_url="https://openrouter.ai/api/v1",
            env_vars=("OPENROUTER_API_KEY",),
            key_prefixes=("sk-or-",),
            key_url="https://openrouter.ai/keys",
        ),
        ProviderInfo(
            id="gemini",
            name="Google Gemini",
            default_model="gemini-4-hydrogen",
            base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
            env_vars=("GEMINI_API_KEY", "GOOGLE_API_KEY"),
            key_prefixes=("AIza",),
            key_url="https://aistudio.google.com/apikey",
        ),
        ProviderInfo(
            id="openai",
            name="OpenAI",
            default_model="gpt-6.2-astra",
            base_url=None,
            env_vars=("OPENAI_API_KEY",),
            # Checked last: "sk-" also prefixes Anthropic and OpenRouter keys.
            key_prefixes=("sk-",),
            key_url="https://platform.openai.com/api-keys",
        ),
        ProviderInfo(
            id="custom",
            name="Other OpenAI-compatible API (Ollama, Groq, LM Studio, ...)",
            default_model=None,
            base_url=None,
            env_vars=(),
            key_prefixes=(),
        ),
    ]
}


def detect_provider(api_key: str) -> Optional[str]:
    """Guess the provider from the shape of an API key."""
    key = api_key.strip()
    for provider in PROVIDERS.values():
        if any(key.startswith(prefix) for prefix in provider.key_prefixes):
            return provider.id
    return None


# A morning journal shouldn't hang: give up on a reply after 90 seconds and
# retry once, so the user gets the "Try again?" prompt within about 3 minutes.
REQUEST_TIMEOUT = 90.0
MAX_RETRIES = 1


class AIError(Exception):
    """A provider error, with a message that's fine to show the user as-is.

    retryable is True when trying again later is likely to work (the service
    is overloaded, rate limited, or unreachable).
    """

    def __init__(self, message: str, retryable: bool = False):
        super().__init__(message)
        self.retryable = retryable


def parse_json(text: str) -> dict:
    """Parse a JSON object out of model output, tolerating code fences or chatter."""
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fenced:
        try:
            return json.loads(fenced.group(1))
        except json.JSONDecodeError:
            pass
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        try:
            return json.loads(text[start : end + 1])
        except json.JSONDecodeError:
            pass
    raise AIError("The model's reply wasn't valid JSON. Try again, or try a different model.")


def _friendly_error(exc: Exception, model: str) -> AIError:
    """Turn an SDK exception into a message a person can act on."""
    name = type(exc).__name__
    if name == "AuthenticationError":
        return AIError("Your API key was rejected. Run `journal setup` to enter a new one.")
    if name == "PermissionDeniedError":
        return AIError(f"Your API key doesn't have access to {model}. Run `journal setup` to change it.")
    if name == "NotFoundError":
        return AIError(f"The model {model!r} wasn't found. Run `journal setup` to pick a different one.")
    if name == "RateLimitError":
        return AIError(
            "Rate limited or out of credits. Wait a moment, or check your account's billing.", retryable=True
        )
    if name == "APITimeoutError":
        return AIError("The AI service is taking too long to respond. It may be overloaded.", retryable=True)
    if name == "APIConnectionError":
        return AIError("Couldn't reach the AI provider. Check your internet connection.", retryable=True)
    status = getattr(exc, "status_code", None)
    if isinstance(status, int) and status >= 500:
        return AIError(
            f"The AI service is busy or temporarily down (error {status}). This usually clears up in a minute.",
            retryable=True,
        )
    message = getattr(exc, "message", None) or str(exc)
    return AIError(f"The AI provider returned an error: {message}")


class AnthropicProvider:
    def __init__(self, api_key: str, model: str):
        import anthropic

        self._anthropic = anthropic
        self.client = anthropic.Anthropic(api_key=api_key, timeout=REQUEST_TIMEOUT, max_retries=MAX_RETRIES)
        self.model = model

    def complete_json(self, system: str, prompt: str, schema: dict) -> dict:
        request = dict(
            model=self.model,
            max_tokens=16000,
            system=system,
            messages=[{"role": "user", "content": prompt}],
        )
        # Pulling tasks out of a journal entry is a light job, so ask for low
        # effort (faster replies). If a policy classifier declines the request,
        # the server retries it on a fallback model inside the same call.
        extras = dict(
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
        try:
            try:
                response = self.client.beta.messages.create(**request, **extras)
            except self._anthropic.BadRequestError:
                # A user-chosen model may not support effort or fallbacks.
                # Retry with structured output alone.
                response = self.client.messages.create(
                    **request,
                    output_config={"format": {"type": "json_schema", "schema": schema}},
                )
        except self._anthropic.APIError as exc:
            raise _friendly_error(exc, self.model) from exc

        if response.stop_reason == "refusal":
            raise AIError("The model declined to process this entry.")
        text = "".join(block.text for block in response.content if block.type == "text")
        return parse_json(text)

    def check(self) -> None:
        """Fail fast at setup if the key doesn't work."""
        try:
            self.client.models.retrieve(self.model)
        except self._anthropic.APIError as exc:
            raise _friendly_error(exc, self.model) from exc


class OpenAICompatibleProvider:
    def __init__(self, api_key: Optional[str], model: str, base_url: Optional[str] = None):
        import openai

        self._openai = openai
        # Local servers like Ollama ignore the key, but the SDK requires one.
        self.client = openai.OpenAI(
            api_key=api_key or "not-needed", base_url=base_url, timeout=REQUEST_TIMEOUT, max_retries=MAX_RETRIES
        )
        self.model = model

    def complete_json(self, system: str, prompt: str, schema: dict) -> dict:
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ]
        try:
            try:
                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    response_format={
                        "type": "json_schema",
                        "json_schema": {"name": "action_items", "strict": True, "schema": schema},
                    },
                )
            except self._openai.BadRequestError:
                # Not every OpenAI-compatible server supports JSON schemas.
                # Fall back to asking for JSON in the prompt.
                messages[0]["content"] = (
                    f"{system}\n\nRespond with only a JSON object matching this JSON schema, "
                    f"and nothing else:\n{json.dumps(schema)}"
                )
                response = self.client.chat.completions.create(model=self.model, messages=messages)
        except self._openai.APIError as exc:
            raise _friendly_error(exc, self.model) from exc

        choice = response.choices[0]
        if getattr(choice.message, "refusal", None):
            raise AIError("The model declined to process this entry.")
        return parse_json(choice.message.content or "")

    def check(self) -> None:
        """Fail fast at setup if the key or server doesn't work."""
        try:
            self.client.models.list()
        except self._openai.APIError as exc:
            raise _friendly_error(exc, self.model) from exc


def make_provider(provider_id: str, api_key: Optional[str], model: str, base_url: Optional[str] = None):
    if provider_id == "anthropic":
        return AnthropicProvider(api_key or "", model)
    info = PROVIDERS.get(provider_id)
    return OpenAICompatibleProvider(api_key, model, base_url or (info.base_url if info else None))
