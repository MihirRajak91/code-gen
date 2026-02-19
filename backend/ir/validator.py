def validate_ir(ir_payload: dict) -> dict:
    required = {"component_tree", "layout", "data", "behavior"}
    missing = sorted(required - set(ir_payload.keys()))
    return {"valid": not missing, "missing": missing, "warnings": []}
