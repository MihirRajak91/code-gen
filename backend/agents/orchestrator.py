from backend.agents.critic import CriticAgent
from backend.agents.emitter import EmitterAgent
from backend.agents.ir_compiler import IRCompilerAgent
from backend.agents.patch_classifier import PatchClassifier
from backend.agents.planner import PlannerAgent
from backend.agents.schema_analyst import SchemaAnalyst


class OrchestratorAgent:
    def __init__(self) -> None:
        self.schema_analyst = SchemaAnalyst()
        self.planner = PlannerAgent()
        self.critic = CriticAgent()
        self.ir_compiler = IRCompilerAgent()
        self.emitter = EmitterAgent()
        self.patch_classifier = PatchClassifier()

    def classify_intent(self, prompt: str) -> str:
        text = prompt.lower()
        if any(token in text for token in ["move", "update", "theme"]):
            return "PATCH"
        return "NEW_GENERATION"
