from backend.ir.compiler import compile_ui_plan
from backend.ir.models import UIPlan
from backend.ir.validator import validate_ir


def _schema() -> dict:
    return {
        "tables": [
            {
                "name": "users",
                "columns": [
                    {"name": "id"},
                    {"name": "name"},
                ],
            }
        ]
    }


def test_validate_ir_accepts_valid_compiled_payload() -> None:
    plan = UIPlan(title="Users", pages=["dashboard"], components=["Card"])
    ir_payload = compile_ui_plan(plan, _schema())
    report = validate_ir(ir_payload, _schema())
    assert report["valid"] is True
    assert report["errors"] == []


def test_validate_ir_rejects_unknown_component_type() -> None:
    plan = UIPlan(title="Users", pages=["dashboard"], components=["Card"])
    ir_payload = compile_ui_plan(plan, _schema())
    ir_payload["component_tree"]["nodes"][1]["type"] = "AlienWidget"

    report = validate_ir(ir_payload, _schema())
    assert report["valid"] is False
    assert any("Component Catalog" in err for err in report["errors"])


def test_validate_ir_rejects_unknown_data_field_reference() -> None:
    plan = UIPlan(title="Users", pages=["dashboard"], components=["Card"])
    ir_payload = compile_ui_plan(plan, _schema())
    ir_payload["data"]["bindings"][0]["field"] = "missing_field"

    report = validate_ir(ir_payload, _schema())
    assert report["valid"] is False
    assert any("does not exist in UISchema" in err for err in report["errors"])


def test_validate_ir_rejects_component_cycle() -> None:
    plan = UIPlan(title="Users", pages=["dashboard"], components=["Card"])
    ir_payload = compile_ui_plan(plan, _schema())
    ir_payload["component_tree"]["nodes"][1]["children"] = ["page"]

    report = validate_ir(ir_payload, _schema())
    assert report["valid"] is False
    assert any("component tree" in err.lower() for err in report["errors"])


def test_validate_ir_rejects_state_cycle() -> None:
    plan = UIPlan(title="Users", pages=["dashboard"], components=["Card"])
    ir_payload = compile_ui_plan(plan, _schema())
    ir_payload["behavior"]["computed_state"] = [
        {"name": "a", "type": "number", "expression": "b", "dependencies": ["b"]},
        {"name": "b", "type": "number", "expression": "a", "dependencies": ["a"]},
    ]

    report = validate_ir(ir_payload, _schema())
    assert report["valid"] is False
    assert any("state graph" in err.lower() for err in report["errors"])
