from backend.ir.compiler import compile_ui_plan
from backend.ir.models import UIPlan


class IRCompilerAgent:
    def compile(self, plan: UIPlan) -> dict:
        return compile_ui_plan(plan)
