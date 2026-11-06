"""Estudio en vivo de principio a fin con el proveedor falso: sector distinto al del kit, sin red."""

from __future__ import annotations

import time
from pathlib import Path

import pandas as pd
import pytest

import backend.deps as deps

from brief_lingua import BRIEF, wait_done as _wait_done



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
    assert all(p["estado"] == "hecho" for p in prog["pasos"]), {p["id"]: p["estado"] for p in prog["pasos"]}  # nada «hecho automático»
    assert client.get(f"/api/projects/{pid}/proposal").status_code == 200
    plan = client.get(f"/api/projects/{pid}/plan").json()
    assert "cliente_medico" not in plan["responsables"] and "agencia" in plan["responsables"]  # sin «equipo médico» fuera de salud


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
