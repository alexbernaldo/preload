"""Validación de los modelos configurados contra el catálogo de OpenRouter (`/models`, que no consume saldo)."""

from __future__ import annotations

from geo import openrouter as orc
from geo import settings as gs

JUEZ_ROLES = ("LLM_MODEL", "LLM_MODEL_WRITER")
ESTUDIO_ROLES = ("LLM_MODEL_PROPOSER", "ENGINE_MODEL_CHATGPT", "ENGINE_MODEL_GEMINI", "ENGINE_MODEL_CLAUDE", "ENGINE_MODEL_PERPLEXITY")


def configured_models(roles: tuple[str, ...]) -> list[str]:
    """Ids de modelo distintos y no vacíos de los roles indicados, en orden."""
    out: list[str] = []
    for r in roles:
        m = gs.get(r).strip()
        if m and m not in out:
            out.append(m)
    return out


def missing_models(roles: tuple[str, ...] = JUEZ_ROLES + ESTUDIO_ROLES) -> list[str] | None:
    """Modelos configurados que no están en el catálogo de OpenRouter. `None` si el catálogo no está disponible."""
    try:
        catalog = {m["id"] for m in orc.list_models() if m.get("id")}
    except Exception:
        cached = orc.cached_models()
        if cached is None:
            return None
        catalog = {m["id"] for m in cached if m.get("id")}
    return [m for m in configured_models(roles) if m not in catalog]
