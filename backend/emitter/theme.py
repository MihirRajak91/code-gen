from __future__ import annotations

DEFAULT_THEME = {
    "radius": "0.5rem",
    "spacing": "1rem",
    "font": "ui-sans-serif",
}


def resolve_theme(override: dict | None = None) -> dict:
    theme = dict(DEFAULT_THEME)
    if override:
        theme.update(override)
    return theme
