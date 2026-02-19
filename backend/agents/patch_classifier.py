from backend.ir.patch import PatchOp


class PatchClassifier:
    def classify(self, instruction: str) -> PatchOp:
        lower = instruction.lower()
        if "theme" in lower:
            return PatchOp(op_type="theme_override", target="layout", payload={"accent": "slate"})
        if "move" in lower:
            return PatchOp(op_type="move_component", target="component_tree", payload={"delta": "left_10"})
        if "update" in lower:
            return PatchOp(op_type="update_prop", target="component_tree", payload={"prop": "title"})
        return PatchOp(op_type="invalid", target="", payload={"reason": "unsupported instruction"})
