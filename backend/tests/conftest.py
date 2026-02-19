from __future__ import annotations

import pytest

from backend.core.llm import LLMClient


@pytest.fixture(autouse=True)
def stub_llm_client(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep tests deterministic even when real API keys are present in env."""

    async def fake_complete(self: LLMClient, prompt: str) -> str:
        return f"[stubbed:{self.model}] {prompt[:120]}"

    async def fake_stream(self: LLMClient, prompt: str):
        yield "["
        yield f"stubbed:{self.model}"
        yield "] "
        yield prompt[:120]

    monkeypatch.setattr(LLMClient, "complete", fake_complete, raising=True)
    monkeypatch.setattr(LLMClient, "stream", fake_stream, raising=True)
