from backend.ir.models import BehaviorIR, ComponentTreeIR, DataIR, LayoutIR, UIPlan


def compile_ui_plan(plan: UIPlan) -> dict:
    component_tree = ComponentTreeIR(
        nodes=[
            {"id": "page", "type": "Page", "children": ["card_1"]},
            {"id": "card_1", "type": plan.components[0] if plan.components else "Card"},
        ]
    )
    layout = LayoutIR(regions=[{"id": "main", "class": "grid grid-cols-1 gap-4"}])
    data = DataIR(entities=[{"name": "users", "fields": []}], bindings=[])
    behavior = BehaviorIR(actions=[{"id": "refresh", "type": "button_click"}], validations=[])

    return {
        "component_tree": component_tree.model_dump(),
        "layout": layout.model_dump(),
        "data": data.model_dump(),
        "behavior": behavior.model_dump(),
    }
