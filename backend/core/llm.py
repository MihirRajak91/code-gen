from typing import AsyncIterator


class LLMClient:
    """Thin wrapper for future Anthropic integration.

    For this scaffold, methods return deterministic placeholders.
    """

    def __init__(self, model: str) -> None:
        self.model = model

    async def complete(self, prompt: str) -> str:
        return f"[stubbed:{self.model}] {prompt[:120]}"

    async def stream(self, prompt: str) -> AsyncIterator[str]:
        yield "["
        yield f"stubbed:{self.model}"
        yield "] "
        yield prompt[:120]
