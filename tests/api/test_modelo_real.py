"""Fase 3 · el modelo que respondió de verdad (no el configurado) llega a la API, a la traza y a las etiquetas de origen."""

from __future__ import annotations

import backend.deps as deps
from brief_lingua import BRIEF, wait_done

MOTORES = ["ChatGPT", "Gemini", "Perplexity", "Claude"]
REAL = "proveedor/modelo-que-respondio"


def _estudio_completo(client, monkeypatch, responde_con: str | None = REAL) -> str:
    if responde_con:
        monkeypatch.setenv("FAKE_OR_RESPOND_MODEL", responde_con)
    pid = client.post("/api/projects", json={"nombre": "Lingua Turia", "tipo": "cliente"}).json()["id"]
    client.post(f"/api/projects/{pid}/brief", json={"texto": BRIEF})
    assert client.post(f"/api/projects/{pid}/study/brands/propose").status_code == 200
    assert client.post(f"/api/projects/{pid}/study/prompts/propose").status_code == 200
    client.put(f"/api/projects/{pid}/study/config", json={"tamano": "rapido", "motores": MOTORES, "repeticiones": 1})
    client.patch(f"/api/projects/{pid}", json={"revision": "continuo"})
    assert client.post(f"/api/projects/{pid}/run", json={"confirmo_coste": True}).status_code == 202
    assert wait_done(client, pid)["estado"] == "completado"
    return pid


def test_la_api_expone_el_modelo_que_respondio_cada_ejecucion(client, fake_openrouter, monkeypatch):
    pid = _estudio_completo(client, monkeypatch)
    resumen = client.get(f"/api/projects/{pid}/study/summary").json()
    assert resumen["modelos_motor"] == {m: [REAL] for m in MOTORES}  # el que respondió, no el configurado para cada motor

    filas = client.get(f"/api/projects/{pid}/executions", params={"tamano": 200}).json()["filas"]
    assert filas and all(f["modelo"] == REAL for f in filas)
    detalle = client.get(f"/api/projects/{pid}/executions/{filas[0]['ejecucion_id']}").json()
    assert detalle["fila"]["modelo"] == REAL


def test_la_traza_y_la_etiqueta_de_origen_usan_el_modelo_que_respondio(client, fake_openrouter, monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "google/gemini-2.5-flash")
    monkeypatch.setenv("LLM_MODEL_WRITER", "anthropic/claude-sonnet-4.5")
    pid = _estudio_completo(client, monkeypatch)
    traza = {t["step"]: t for t in client.get(f"/api/projects/{pid}/traces").json() if t.get("step")}
    for paso in ("intake", "judge", "plan", "write", "review"):
        assert traza[paso]["model"] == REAL, (paso, traza[paso]["model"])
    for paso in ("detect", "metrics", "market", "findings", "export"):
        assert traza[paso]["model"] is None, paso  # los pasos por código no usan ningún modelo
    assert "google/gemini-2.5-flash" not in str(traza) and "anthropic/claude-sonnet-4.5" not in str(traza)

    secciones = client.get(f"/api/projects/{pid}/proposal").json()["secciones"]
    assert secciones and all(s["origen"] == {"origen": "ia", "modelo": REAL} for s in secciones)


def test_el_anexo_de_metadatos_lista_los_modelos_reales(client, fake_openrouter, monkeypatch):
    pid = _estudio_completo(client, monkeypatch)
    meta = client.get(f"/api/projects/{pid}/proposal").json()["metadatos"]
    assert {m["motor"]: m["modelos"] for m in meta["motores"]} == {m: [REAL] for m in MOTORES}
    assert {m["rol"] for m in meta["modelos"]} == {"Ficha de la marca", "Juez de las respuestas", "Estrategia y plan", "Redacción de la propuesta", "Revisión normativa"}
    assert all(m["modelo"] == REAL for m in meta["modelos"])
    assert meta["ejecuciones"] and meta["ejecuciones"] > 0


def test_repetir_el_analisis_desde_la_cache_mantiene_el_modelo_real(client, fake_openrouter, monkeypatch):
    """Los resultados servidos desde caché siguen declarando el modelo que respondió cuando se pagaron."""
    _estudio_completo(client, monkeypatch)
    monkeypatch.delenv("FAKE_OR_RESPOND_MODEL")  # ahora el servidor respondería con otro, pero todo viene de la caché
    pid2 = _estudio_completo(client, monkeypatch, responde_con=None)
    traza = {t["step"]: t for t in client.get(f"/api/projects/{pid2}/traces").json() if t.get("step")}
    assert traza["judge"]["model"] == REAL and traza["judge"]["cache_hits"] > 0 and traza["judge"]["llm_calls"] == 0


def test_estudio_subido_por_csv_no_inventa_modelos(client):
    import pandas as pd
    from pathlib import Path

    pid = client.post("/api/projects", json={"nombre": "kit", "tipo": "cliente"}).json()["id"]
    study = deps._store.study_dir(pid)
    study.mkdir(parents=True, exist_ok=True)
    kit = Path(__file__).resolve().parents[2] / "geo" / "reference_data"
    for k in ("ejecuciones", "marcas", "banco_prompts"):
        pd.read_csv(kit / f"{k}.csv", encoding="utf-8-sig", dtype=str, keep_default_na=False).to_csv(study / f"{k}.csv", index=False, encoding="utf-8-sig")
    resumen = client.get(f"/api/projects/{pid}/study/summary").json()
    assert resumen["modelos_motor"] is None
    fila = client.get(f"/api/projects/{pid}/executions", params={"tamano": 1}).json()["filas"][0]
    assert fila["modelo"] is None
