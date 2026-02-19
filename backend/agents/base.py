from __future__ import annotations

from abc import ABC, abstractmethod
from typing import AsyncIterator

from pydantic import BaseModel, Field


class AgentMessage(BaseModel):
    role: str
    content: str
    agent_id: str
    metadata: dict = Field(default_factory=dict)


class AgentContext(BaseModel):
    session_id: str
    prompt: str = ""
    metadata: dict = Field(default_factory=dict)


class BaseAgent(ABC):
    def __init__(self, agent_id: str, model: str, system_prompt: str) -> None:
        self.agent_id = agent_id
        self.model = model
        self.system_prompt = system_prompt

    @abstractmethod
    async def execute(self, context: AgentContext) -> AgentMessage:
        ...

    @abstractmethod
    async def stream(self, context: AgentContext) -> AsyncIterator[str]:
        ...
