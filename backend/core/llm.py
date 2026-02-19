from __future__ import annotations

from typing import Any, AsyncIterator

from backend.core.config import settings

try:
    from openai import AsyncOpenAI
except Exception:  # pragma: no cover - optional runtime dependency safety
    AsyncOpenAI = None

try:
    from anthropic import AsyncAnthropic
except Exception:  # pragma: no cover - optional runtime dependency safety
    AsyncAnthropic = None


class LLMClient:
    """Provider-aware LLM wrapper with deterministic fallback for local/dev runs."""

    def __init__(self, model: str) -> None:
        self.model = model
        self.provider = settings.llm_provider.strip().lower() or "openai"
        self._openai_client = None
        self._anthropic_client = None

        if model.endswith("-stub"):
            return

        # Provider selection:
        # - LLM_PROVIDER=openai|anthropic forces provider.
        # - LLM_PROVIDER=auto tries OpenAI first, then Anthropic.
        configured = self.provider if self.provider in {"openai", "anthropic", "auto"} else "openai"
        openai_api_key = settings.openai_api_key.strip()
        anthropic_api_key = settings.anthropic_api_key.strip()
        openai_base_url = settings.openai_base_url.strip()

        if configured in {"openai", "auto"} and AsyncOpenAI is not None and openai_api_key:
            client_kwargs: dict[str, str] = {"api_key": openai_api_key}
            if openai_base_url:
                client_kwargs["base_url"] = openai_base_url
            self._openai_client = AsyncOpenAI(**client_kwargs)
            self.provider = "openai"
            return

        if configured in {"anthropic", "auto"} and AsyncAnthropic is not None and anthropic_api_key:
            self._anthropic_client = AsyncAnthropic(api_key=anthropic_api_key)
            self.provider = "anthropic"
            return

        self.provider = "stub"

    @staticmethod
    def _stub_text(model: str, prompt: str) -> str:
        return f"[stubbed:{model}] {prompt[:120]}"

    @staticmethod
    def _coerce_text(content: Any) -> str:
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            parts: list[str] = []
            for block in content:
                text = getattr(block, "text", None)
                if isinstance(text, str) and text:
                    parts.append(text)
                    continue
                if isinstance(block, dict):
                    block_text = block.get("text")
                    if isinstance(block_text, str) and block_text:
                        parts.append(block_text)
            return "".join(parts).strip()
        return ""

    async def _complete_openai(self, prompt: str) -> str:
        if self._openai_client is None:
            return self._stub_text(self.model, prompt)

        try:
            response = await self._openai_client.chat.completions.create(
                model=self.model,
                temperature=0,
                messages=[{"role": "user", "content": prompt}],
            )
            if response.choices and response.choices[0].message:
                content = response.choices[0].message.content
                if isinstance(content, str) and content.strip():
                    return content.strip()
            return self._stub_text(self.model, prompt)
        except Exception:
            return self._stub_text(self.model, prompt)

    async def _complete_anthropic(self, prompt: str) -> str:
        if self._anthropic_client is None:
            return self._stub_text(self.model, prompt)

        try:
            message = await self._anthropic_client.messages.create(
                model=self.model,
                max_tokens=512,
                temperature=0,
                messages=[{"role": "user", "content": prompt}],
            )
            text = self._coerce_text(getattr(message, "content", ""))
            return text or self._stub_text(self.model, prompt)
        except Exception:
            return self._stub_text(self.model, prompt)

    async def complete(self, prompt: str) -> str:
        if self.provider == "openai":
            return await self._complete_openai(prompt)
        if self.provider == "anthropic":
            return await self._complete_anthropic(prompt)
        if self.provider == "stub":
            return self._stub_text(self.model, prompt)
        return self._stub_text(self.model, prompt)

    async def stream(self, prompt: str) -> AsyncIterator[str]:
        if self.provider == "openai" and self._openai_client is not None:
            try:
                stream = await self._openai_client.chat.completions.create(
                    model=self.model,
                    temperature=0,
                    messages=[{"role": "user", "content": prompt}],
                    stream=True,
                )
                async for chunk in stream:
                    if not chunk.choices:
                        continue
                    delta = chunk.choices[0].delta
                    token = getattr(delta, "content", None)
                    if isinstance(token, str) and token:
                        yield token
                return
            except Exception:
                pass

        if self.provider == "anthropic" and self._anthropic_client is not None:
            try:
                async with self._anthropic_client.messages.stream(
                    model=self.model,
                    max_tokens=512,
                    temperature=0,
                    messages=[{"role": "user", "content": prompt}],
                ) as stream:
                    async for token in stream.text_stream:
                        yield token
                return
            except Exception:
                pass

        # Deterministic fallback.
        if self.provider in {"openai", "anthropic", "stub"}:
            yield "["
            yield f"stubbed:{self.model}"
            yield "] "
            yield prompt[:120]
