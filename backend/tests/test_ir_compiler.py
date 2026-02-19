import json
from pathlib import Path

from backend.ir.compiler import compile_ui_plan
from backend.ir.models import UIPlan


EXPECTED = Path(__file__).parent / "fixtures" / "expected_ir.json"


def test_compile_contains_all_segments() -> None:
    plan = UIPlan(title="x", pages=["dashboard"], components=["Card"])
    ir_payload = compile_ui_plan(plan)
    assert set(ir_payload.keys()) == {"component_tree", "layout", "data", "behavior"}


def test_compile_snapshot() -> None:
    plan = UIPlan(title="x", pages=["dashboard"], components=["Card"])
    ir_payload = compile_ui_plan(plan)
    expected = json.loads(EXPECTED.read_text())
    assert ir_payload == expected
