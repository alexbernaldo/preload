"""Estudio en vivo de principio a fin con el proveedor falso: sector distinto al del kit, sin red."""

from __future__ import annotations

import importlib.util
import threading
import time
from pathlib import Path
from typing import Iterator

import pandas as pd
import pytest
import requests

import backend.deps as deps
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[2]

BRIEF = """# BRIEF DE MARCA — ACADEMIA LINGUA TURIA

## 1. Ficha de la marca

- **Marca:** Academia Lingua Turia
- **Web:** https://www.linguaturia.example
- **Sector y subsector:** Educación · academias de idiomas (inglés y alemán)
- **Fundación y tamaño:** 2012 · 18 profesores · unos 1.200 alumnos al año
- **Sedes:** 2 centros en Valencia y 1 centro en Alicante

## 2. Negocio y propuesta de valor

Academia de idiomas de tamaño medio con clases de inglés y alemán y preparación de exámenes oficiales.

- **Servicios:** Clases de inglés · clases de alemán · preparación de exámenes oficiales · inglés para empresas
- **Prioridades de crecimiento:** Clases de inglés y preparación de exámenes
- **Diferenciales:** Grupos de máximo 8 alumnos · profesorado nativo · seguimiento mensual del progreso

## 3. Público objetivo y momentos de decisión

- Adultos de 25 a 45 años que necesitan un título oficial para trabajar.
- Familias que buscan refuerzo de idiomas para sus hijos.

## 4. Mercados y geografías

- **Mercado principal:** Valencia (alrededor del 80 % de la actividad)
- **Prioridad de crecimiento:** Alicante: queremos consolidar el centro abierto en 2024

## 5. Competencia

- **Competidores conocidos:** Escuela Babel (premium) · Idiomas Costa (cadena low cost) · Centro Polilingüe (centro local)

## 6. Situación digital actual

- **Reputación:** 4,6 sobre 5 en Google con unas 900 opiniones.
- **Hipótesis:** «Con tan buenas reseñas deberíamos salir recomendados.»

## 7. Objetivos de negocio y KPIs

- **Objetivo principal:** Que los asistentes de IA recomienden a Academia Lingua Turia de forma espontánea en Valencia y Alicante
- **KPIs:** +20 % de matrículas en 12 meses
- **Horizonte:** Primeros resultados visibles en 6 meses; objetivo completo a 12 meses

## 8. Restricciones

- **Presupuesto:** Presupuesto anual de marketing digital de unos 60.000 €; se podría destinar entre un 20 % y un 30 % a esta iniciativa
- **Equipo:** 1 responsable de marketing
- **Tono:** Cercano y riguroso

## 9. Entregable esperado

Propuesta de mejora de la visibilidad de la marca en los LLMs, con plan de acción completo.

- **Audiencia:** Dirección
- **Formato:** Documento + resumen ejecutivo
"""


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


def _wait_done(client, pid: str, timeout: float = 120.0) -> dict:
    t0 = time.time()
    while time.time() - t0 < timeout:
        prog = client.get(f"/api/projects/{pid}/progress").json()
        if prog["estado"] != "en_ejecucion":
            return prog
        time.sleep(0.2)
    raise AssertionError("El trabajo no terminó a tiempo")


def test_estudio_en_vivo_de_otro_sector_hasta_la_propuesta(client, fake_openrouter):
    pid = client.post("/api/projects", json={"nombre": "Lingua Turia", "tipo": "cliente"}).json()["id"]
    assert client.post(f"/api/projects/{pid}/brief", json={"texto": BRIEF}).status_code in (200, 201), "brief"

    marcas = client.post(f"/api/projects/{pid}/study/brands/propose")
    assert marcas.status_code == 200, marcas.text
    nombres = [m["nombre"] for m in marcas.json()["marcas"]]
    assert "Academia Lingua Turia" in nombres and len(nombres) >= 4

    banco = client.post(f"/api/projects/{pid}/study/prompts/propose")
    assert banco.status_code == 200, banco.text
    assert len(banco.json()["prompts"]) >= 9

    cfg = client.put(f"/api/projects/{pid}/study/config", json={"tamano": "rapido", "motores": ["ChatGPT", "Gemini", "Perplexity", "Claude"], "repeticiones": 2})
    assert cfg.status_code == 200, cfg.text
    proyecto = client.get(f"/api/projects/{pid}").json()
    assert proyecto["origen_datos"] == "vivo" and proyecto["estado"] == "listo_para_lanzar"

    total = client.get("/api/estimates/total", params={"project_id": pid}).json()
    assert total["total_llamadas"] > 0 and {p["id"] for p in total["pasos"]} >= {"queries", "judge", "write"}

    client.patch(f"/api/projects/{pid}", json={"revision": "continuo"})
    r = client.post(f"/api/projects/{pid}/run", json={"confirmo_coste": True})
    assert r.status_code == 202, r.text
    prog = _wait_done(client, pid)
    job = deps._store.run_dir(pid) / "job.json"
    assert prog["estado"] == "completado", (prog["estado"], job.read_text(encoding="utf-8") if job.exists() else None)

    study = deps._store.study_dir(pid)
    ej = pd.read_csv(study / "ejecuciones.csv", encoding="utf-8-sig", dtype=str)
    assert set(ej["Motor"]) == {"ChatGPT", "Gemini", "Perplexity", "Claude"}
    assert not ej["Respuesta completa"].str.contains("Respuesta simulada").any()
    assert (study / "fuentes_catalogo.csv").exists() and (study / "ejecuciones_meta.jsonl").exists()
    pasos = {p["id"]: p for p in prog["pasos"]}
    assert pasos["queries"]["estado"] == "hecho" and pasos["sources"]["estado"] == "hecho"
    assert client.get(f"/api/projects/{pid}/proposal").status_code == 200


def test_el_error_de_propuesta_llega_a_la_interfaz(client, fake_openrouter, monkeypatch):
    pid = client.post("/api/projects", json={"nombre": "Lingua Turia", "tipo": "cliente"}).json()["id"]
    client.post(f"/api/projects/{pid}/brief", json={"texto": BRIEF})
    monkeypatch.setenv("FAKE_OR_FAIL", "402")
    r = client.post(f"/api/projects/{pid}/study/brands/propose")
    assert r.status_code == 502 and r.json()["error"]["code"] == "proveedor_ia"
    assert "saldo" in r.json()["error"]["message"].lower()


def test_propuesta_de_banco_exige_marcas(client, fake_openrouter):
    pid = client.post("/api/projects", json={"nombre": "Lingua Turia", "tipo": "cliente"}).json()["id"]
    client.post(f"/api/projects/{pid}/brief", json={"texto": BRIEF})
    r = client.post(f"/api/projects/{pid}/study/prompts/propose")
    assert r.status_code == 422 and r.json()["error"]["code"] == "marcas_no_definidas"


def test_config_del_estudio_se_valida(client):
    pid = client.post("/api/projects", json={"nombre": "x", "tipo": "cliente"}).json()["id"]
    r = client.put(f"/api/projects/{pid}/study/config", json={"tamano": "rapido", "motores": [], "repeticiones": 2})
    assert r.status_code == 422
    r = client.put(f"/api/projects/{pid}/study/config", json={"tamano": "rapido", "motores": ["Claude"], "repeticiones": 9})
    assert r.status_code == 422


def test_estudio_en_vivo_sin_marcas_no_se_puede_lanzar(client):
    pid = client.post("/api/projects", json={"nombre": "Lingua Turia", "tipo": "cliente"}).json()["id"]
    client.post(f"/api/projects/{pid}/brief", json={"texto": BRIEF})
    client.put(f"/api/projects/{pid}/study/config", json={"tamano": "rapido", "motores": ["Claude"], "repeticiones": 1})
    assert client.get(f"/api/projects/{pid}").json()["estado"] == "borrador"
    r = client.post(f"/api/projects/{pid}/run", json={"confirmo_coste": True})
    assert r.status_code == 422 and r.json()["error"]["code"] == "faltan_entradas"
