def select_template(ui_plan: dict) -> str:
    pages = ui_plan.get("pages", [])
    if any(page in {"form", "editor"} for page in pages):
        return "form"
    return "dashboard"
