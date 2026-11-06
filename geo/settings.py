"""Ajustes persistentes: lectura/escritura de .env en tiempo de llamada."""

from __future__ import annotations

import contextvars
import os
from pathlib import Path
from typing import Any

ROOT_DIR: Path = Path(__file__).resolve().parent.parent
ENV_PATH: Path = ROOT_DIR / ".env"

DEFAULTS: dict[str, str] = {
    "LLM_PROVIDER": "mock",
    "OPENROUTER_API_KEY": "",
    "OPENROUTER_BASE_URL": "https://openrouter.ai/api/v1",
    "LLM_MODEL": "google/gemini-2.5-flash",
    "LLM_MODEL_WRITER": "anthropic/claude-sonnet-4.5",
    "LLM_MODEL_PROPOSER": "google/gemini-2.5-flash",
    "GEO_DATA_DIR": "./data",
    "GEO_EJEMPLO": "1",
    "LLM_CONCURRENCY": "8",
    "MAX_LLM_CALLS": "1500",
    "MAX_BUDGET_EUR": "5.0",
    "USD_EUR": "0.92",
    "ENGINE_MODEL_CHATGPT": "openai/gpt-4o-mini",
    "ENGINE_MODEL_GEMINI": "google/gemini-2.5-flash",
    "ENGINE_MODEL_CLAUDE": "anthropic/claude-haiku-4.5",
    "ENGINE_MODEL_PERPLEXITY": "perplexity/sonar",
    "ANTHROPIC_API_KEY": "",
    "OPENAI_API_KEY": "",
    "PRESENTATION_MODE": "0",
    "AGENCY_NAME": "Reload",  # firma del correo comercial del modo prospecto
    "CONSULTANT_NAME": "",
    # Búsqueda web por motor (ver geo/search_config.py) y tope de tokens de salida por motor.
    "ENGINE_SEARCH_CHATGPT": "parallel:fast:3",
    "ENGINE_SEARCH_GEMINI": "parallel:fast:6",
    "ENGINE_SEARCH_CLAUDE": "parallel:fast:3",
    "ENGINE_SEARCH_PERPLEXITY": "nativa",
    "PROPOSER_SEARCH": "parallel:fast:5",  # búsqueda web de la propuesta de marcas (misma sintaxis que ENGINE_SEARCH_*)
    "LLM_MAX_TOKENS": "10000",  # tope de salida de las llamadas JSON del análisis (solo se paga lo generado)
    "ENGINE_MAX_TOKENS": "3000",
    "ENGINE_MAX_TOKENS_GEMINI": "4000",
    # Modo compartido (la app se enseña a un invitado a través de un túnel; ver docs/compartir.md)
    "HOSTED": "0",
    "ACCESS_CODE_HASH": "",  # hash del código de acceso (scripts/generar_codigo_acceso.py)
    "SESSION_HOURS": "48",
    "SHARED_BUDGET_EUR": "1.0",  # tope total de gasto con la clave del anfitrión en modo compartido
    "SHARED_EXAMPLES": "Auditoría GEO · International House Madrid",  # proyectos de ejemplo en solo lectura (separados por «|»); el del kit siempre lo es
}

SECRET_KEYS: set[str] = {"OPENROUTER_API_KEY", "ANTHROPIC_API_KEY", "OPENAI_API_KEY"}

# Clave de OpenRouter de la sesión de un invitado (solo en memoria, nunca en .env ni en logs). Se propaga con el contexto
# de la petición y del trabajo que lanza; ninguna otra sesión la ve.
_CLAVE_SESION: contextvars.ContextVar[str | None] = contextvars.ContextVar("clave_openrouter_sesion", default=None)


def clave_sesion() -> str | None:
    """Clave propia del invitado en el contexto actual, si la ha puesto."""
    return _CLAVE_SESION.get() or None


def fijar_clave_sesion(clave: str | None) -> contextvars.Token:
    return _CLAVE_SESION.set((clave or "").strip() or None)


def hosted() -> bool:
    """Modo compartido: solo si la variable HOSTED lo activa; en local todo sigue igual."""
    return os.environ.get("HOSTED", DEFAULTS["HOSTED"]).strip().lower() in ("1", "true", "si", "sí", "on")


def _strip_inline_comment(value: str) -> str:
    if " #" in value:
        return value.split(" #", 1)[0].rstrip()
    return value


def get(key: str) -> str:
    if key == "OPENROUTER_API_KEY" and clave_sesion():
        return clave_sesion() or ""
    if key == "PRESENTATION_MODE" and hosted():
        return "1"  # el invitado siempre ve el modo presentación
    raw = os.environ.get(key)
    if raw is None:
        raw = DEFAULTS.get(key, "")
    if key not in SECRET_KEYS:
        raw = _strip_inline_comment(raw)
    return raw.strip() if key not in SECRET_KEYS else raw


def get_int(key: str) -> int:
    v = get(key).strip()
    # quitar comentarios
    v = v.split("#")[0].strip() if key not in SECRET_KEYS else v.strip()
    return int(v) if v else int(DEFAULTS.get(key, "0") or 0)


def get_float(key: str) -> float:
    v = get(key).strip()
    v = v.split("#")[0].strip() if key not in SECRET_KEYS else v.strip()
    return float(v) if v else float(DEFAULTS.get(key, "0") or 0)


def current() -> dict[str, str]:
    out: dict[str, str] = {}
    for k in DEFAULTS:
        out[k] = get(k)
    return out


def mask(secret: str) -> str:
    s = (secret or "").strip()
    if not s:
        return ""
    if len(s) <= 8:
        return "…" + s[-4:] if len(s) >= 4 else "…"
    return s[:6] + "…" + s[-4:]


def has_openrouter_key() -> bool:
    return bool(get("OPENROUTER_API_KEY").strip())


def save(values: dict[str, str]) -> Path:
    # leer lineas existentes
    lines: list[str] = []
    if ENV_PATH.exists():
        lines = ENV_PATH.read_text(encoding="utf-8").splitlines()
    # mapear claves existentes
    existing: dict[str, int] = {}
    for i, line in enumerate(lines):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if "=" in stripped:
            k = stripped.split("=", 1)[0].strip()
            existing[k] = i
    for key, val in values.items():
        new_line = f"{key}={val}"
        if key in existing:
            lines[existing[key]] = new_line
        else:
            lines.append(new_line)
            existing[key] = len(lines) - 1
    # chmod 600
    ENV_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    try:
        ENV_PATH.chmod(0o600)
    except Exception:
        pass
    # actualizar os.environ
    for key, val in values.items():
        os.environ[key] = val
    return ENV_PATH