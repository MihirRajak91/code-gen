def resolve_layout_classes(layout_ir: dict) -> dict:
    regions = layout_ir.get("regions", [])
    for region in regions:
        region.setdefault("class", "grid grid-cols-1 gap-4")
    return {"regions": regions}
