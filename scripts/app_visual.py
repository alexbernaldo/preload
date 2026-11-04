"""Arranca la aplicación para la comprobación visual SIN red: servidor falso de OpenRouter, cachés y ajustes aislados.

Uso: python scripts/app_visual.py [carpeta_de_trabajo]   (por defecto, una carpeta temporal del sistema)
Nada se escribe en el repositorio ni en `.env`; el servidor falso atiende en 127.0.0.1:8765 y la app en 127.0.0.1:8000.
"""

from __future__ import annotations

import importlib.util
import os
import sys
import tempfile
import threading
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
WORK = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.gettempdir()) / "preload_visual"
WORK.mkdir(parents=True, exist_ok=True)

os.environ.update(
    GEO_DATA_DIR=str(WORK / "data"), LLM_PROVIDER="openrouter", OPENROUTER_API_KEY="clave-falsa-visual",
    OPENROUTER_BASE_URL="http://127.0.0.1:8765", LLM_CONCURRENCY="4", MAX_BUDGET_EUR="50", GEO_EJEMPLO="1",
)
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

import geo.settings as _ajustes  # noqa: E402

# Los modelos de un `.env` real (p. ej. los de la prueba con OpenRouter) no existen en el catálogo del servidor falso: valores por defecto
os.environ.update({k: v for k, v in _ajustes.DEFAULTS.items() if k.startswith(("ENGINE_MODEL", "LLM_MODEL"))})

spec = importlib.util.spec_from_file_location("fake_openrouter", ROOT / "scripts" / "fake_openrouter.py")
fake = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fake)  # type: ignore[union-attr]
httpd = fake.make_server(8765)
threading.Thread(target=httpd.serve_forever, daemon=True).start()

import requests  # noqa: E402

_orig = requests.sessions.Session.request


def _solo_local(self, method, url, *a, **kw):
    if urlparse(str(url)).hostname not in ("127.0.0.1", "localhost"):
        raise RuntimeError(f"Red bloqueada en la comprobación visual: {url}")
    return _orig(self, method, url, *a, **kw)


requests.sessions.Session.request = _solo_local  # type: ignore[method-assign]

import geo.engines.openrouter_engine as eng  # noqa: E402
import geo.llm as llm  # noqa: E402
import geo.settings as gs  # noqa: E402

llm.CACHE_DIR = WORK / "cache_llm"
eng.CACHE_DIR = WORK / "cache_engines"
gs.ENV_PATH = WORK / "env_aislado"

import uvicorn  # noqa: E402
from backend.main import app  # noqa: E402

uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")
