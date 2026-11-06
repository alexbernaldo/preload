"""Configuración común de pytest: asegura que la raíz del repositorio esté en sys.path."""

import os
from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import pytest

from geo.config import BRIEF_MD, RUNS_DIR


@pytest.fixture(scope="session", autouse=True)
def _demo_run_ready() -> None:
    os.environ["LLM_PROVIDER"] = "mock"
    os.environ["OPENROUTER_API_KEY"] = ""
    if not (RUNS_DIR / "demo" / "propuesta.json").exists():
        from geo.orchestrator import Run

        Run(run_id="demo", modo="cliente", brief_path=BRIEF_MD, provider="mock").run_all(auto_approve=True)


# El `.env` del desarrollador (modelos reales, tope de gasto, búsqueda por motor) no debe influir en los tests: cada test parte de
# los valores por defecto de la aplicación y de modelos que conoce el catálogo del servidor falso.
_AJUSTES_DE_TEST = {
    "ENGINE_MODEL_CHATGPT": "openai/gpt-4o-mini",
    "ENGINE_MODEL_GEMINI": "google/gemini-2.5-flash",
    "ENGINE_MODEL_CLAUDE": "anthropic/claude-haiku-4.5",
    "ENGINE_MODEL_PERPLEXITY": "perplexity/sonar",
    "LLM_MODEL": "google/gemini-2.5-flash",
    "LLM_MODEL_WRITER": "anthropic/claude-sonnet-4.5",
    "LLM_MODEL_PROPOSER": "google/gemini-2.5-flash",
    "MAX_BUDGET_EUR": "5.0",
}
_AJUSTES_A_QUITAR = ("ENGINE_SEARCH_CHATGPT", "ENGINE_SEARCH_GEMINI", "ENGINE_SEARCH_CLAUDE", "ENGINE_SEARCH_PERPLEXITY",
                     "ENGINE_MAX_TOKENS", "ENGINE_MAX_TOKENS_GEMINI", "ENGINE_MAX_TOKENS_CLAUDE", "ENGINE_MAX_TOKENS_CHATGPT",
                     "ENGINE_MAX_TOKENS_PERPLEXITY", "PRESENTATION_MODE", "MAX_LLM_CALLS", "LLM_CONCURRENCY")


@pytest.fixture(autouse=True)
def _aislar_del_env_real(monkeypatch: pytest.MonkeyPatch) -> None:
    for k, v in _AJUSTES_DE_TEST.items():
        monkeypatch.setenv(k, v)
    for k in _AJUSTES_A_QUITAR:
        monkeypatch.delenv(k, raising=False)
