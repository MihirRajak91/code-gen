from __future__ import annotations

from backend.ir.models import UIPlan


class PlannerAgent:
    def build_plan(self, prompt: str, schema: dict | None = None) -> UIPlan:
        title = "Generated UI from prompt"
        pages = ["dashboard"]
        components = ["Card", "Table"]
        if "form" in prompt.lower():
            pages = ["form"]
            components = ["Card", "Button"]
        return UIPlan(title=title, pages=pages, components=components, notes="POC planner stub")
