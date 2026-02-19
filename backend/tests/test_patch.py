from backend.agents.patch_classifier import PatchClassifier
from backend.ir.patch import PatchOp, apply_patch


BASE_IR = {
    "component_tree": {"root": "Page", "nodes": []},
    "layout": {"regions": []},
    "data": {"entities": [], "bindings": []},
    "behavior": {"actions": [], "validations": []},
}


def test_patch_classifier_returns_typed_patch() -> None:
    classifier = PatchClassifier()
    patch = classifier.classify("move table left 10")
    assert isinstance(patch, PatchOp)
    assert patch.op_type == "move_component"


def test_apply_patch_updates_behavior_for_move() -> None:
    patch = PatchOp(op_type="move_component", target="component_tree", payload={"delta": "left_10"})
    updated = apply_patch(BASE_IR, patch)
    assert "applied_ops" in updated["behavior"]
    assert len(updated["behavior"]["applied_ops"]) == 1
