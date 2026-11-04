"""Fixtures para los tests de la API."""

from __future__ import annotations

import importlib.util
import os
import threading
import time
from pathlib import Path
from typing import Iterator
from urllib.parse import urlparse

import pytest
import requests
from fastapi.testclient import TestClient

import backend.deps as deps
from backend.main import app
from backend.services.events import EventBus
from backend.services.runner import JobRunner
from backend.services.store import ProjectStore

from geo.config import BRIEF_MD

ROOT = Path(__file__).resolve().parents[2]
KIT_DIR = ROOT / "geo" / "reference_data"
BRIEF_PATH = BRIEF_MD


@pytest.fixture(autouse=True)
def setup_api_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    data_dir = tmp_path / "data" / "projects"
    data_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("GEO_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    monkeypatch.setenv("OPENROUTER_API_KEY", "")

    store = ProjectStore(data_dir)
    bus = EventBus()
    runner = JobRunner(store, bus)

    monkeypatch.setattr(deps, "_store", store)
    monkeypatch.setattr(deps, "_bus", bus)
    monkeypatch.setattr(deps, "_runner", runner)

    yield

    running = runner.running_pid()
    if running:
        try:
            runner.cancel(running)
            runner.join(timeout=2.0)
        except Exception:
            pass


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def kit_brief_text() -> str:
    return BRIEF_PATH.read_text(encoding="utf-8")


@pytest.fixture
def kit_csvs() -> dict[str, Path]:
    return {
        "ejecuciones.csv": KIT_DIR / "ejecuciones.csv",
        "marcas.csv": KIT_DIR / "marcas.csv",
        "banco_prompts.csv": KIT_DIR / "banco_prompts.csv",
    }


@pytest.fixture
def fake_openrouter(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[str]:
    spec = importlib.util.spec_from_file_location("fake_openrouter", ROOT / "scripts" / "fake_openrouter.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    httpd = mod.make_server(0)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"

    import geo.engines.openrouter_engine as eng
    import geo.llm as llm
    import geo.openrouter as orc
    import geo.study.sources as sources

    mod.reset_state()
    monkeypatch.delenv("FAKE_OR_FAIL", raising=False)
    monkeypatch.setenv("OPENROUTER_BASE_URL", base)
    monkeypatch.setenv("OPENROUTER_API_KEY", "clave-falsa-de-test")
    monkeypatch.setenv("LLM_PROVIDER", "openrouter")
    monkeypatch.setenv("MAX_BUDGET_EUR", "50")
    monkeypatch.setenv("LLM_MODEL", "fake/model")
    monkeypatch.setenv("LLM_MODEL_WRITER", "fake/model")
    monkeypatch.setenv("LLM_MODEL_PROPOSER", "fake/model")
    monkeypatch.setattr(llm, "CACHE_DIR", tmp_path / "cache_llm")
    monkeypatch.setattr(eng, "CACHE_DIR", tmp_path / "cache_engines")
    monkeypatch.setattr(sources, "global_cache_path", lambda: tmp_path / "cache_dominios" / "dominios.json")
    monkeypatch.setitem(orc._models_cache, "data", None)
    monkeypatch.setitem(orc._models_cache, "ts", 0.0)
    llm.reset_llm_stats()

    orig = requests.sessions.Session.request

    def guarded(self, method, url, *a, **kw):
        if urlparse(str(url)).hostname not in ("127.0.0.1", "localhost"):
            raise AssertionError(f"Llamada de red no permitida en tests: {url}")
        return orig(self, method, url, *a, **kw)

    monkeypatch.setattr(requests.sessions.Session, "request", guarded)
    yield base
    httpd.shutdown()
    httpd.server_close()
