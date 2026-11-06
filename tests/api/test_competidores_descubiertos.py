"""Descubrimiento de competidores: marcas que los asistentes recomiendan y el estudio no monitoriza."""

from __future__ import annotations

import shutil
from pathlib import Path

import pandas as pd

import backend.deps as deps
from brief_lingua import BRIEF

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "estudio_sin_apariciones"


def _proyecto_con_estudio(client) -> str:
    pid = client.post("/api/projects", json={"nombre": "Lingua Turia", "tipo": "cliente"}).json()["id"]
    client.post(f"/api/projects/{pid}/brief", json={"texto": BRIEF})
    study = deps._store.study_dir(pid)
    study.mkdir(parents=True, exist_ok=True)
    for f in ("ejecuciones.csv", "banco_prompts.csv", "marcas.csv", "fuentes_catalogo.csv"):
        shutil.copy(FIXTURE / f, study / f)
    return pid


def test_la_api_lista_las_marcas_recomendadas_que_no_se_monitorizan(client):
    pid = _proyecto_con_estudio(client)
    cand = client.get(f"/api/projects/{pid}/market/discovered").json()["candidatas"]
    por_nombre = {c["nombre"]: c for c in cand}
    tec = por_nombre["TEC School of English"]
    assert tec["apariciones"] == 3 and set(tec["motores"]) == {"ChatGPT", "Claude", "Gemini"} and tec["evidencia_ids"] == ["EJ-0009", "EJ-0010", "EJ-0012"]
    assert "GoStudent" in por_nombre and "Cambly" in por_nombre
    assert cand == sorted(cand, key=lambda c: (-c["apariciones"], -len(c["motores"]), c["nombre"].lower()))
    marcas = set(pd.read_csv(FIXTURE / "marcas.csv", encoding="utf-8-sig")["Marca"])
    assert not marcas & set(por_nombre)  # ninguna de las ya monitorizadas
    for ruido in ("Atención y seguimiento", "Tamaño del grupo", "B2", "IELTS", "Recursos y servicios"):  # encabezados, exámenes y niveles
        assert ruido not in por_nombre


def test_anadir_candidatas_las_incorpora_a_marcas_y_ya_no_se_listan(client):
    pid = _proyecto_con_estudio(client)
    antes = len(pd.read_csv(deps._store.study_dir(pid) / "marcas.csv", encoding="utf-8-sig"))
    r = client.post(f"/api/projects/{pid}/market/discovered/add", json={"nombres": ["TEC School of English", "GoStudent"]})
    assert r.status_code == 200 and r.json() == {"anadidas": ["TEC School of English", "GoStudent"], "marcas": antes + 2}
    df = pd.read_csv(deps._store.study_dir(pid) / "marcas.csv", encoding="utf-8-sig")
    assert {"TEC School of English", "GoStudent"} <= set(df["Marca"])
    assert df.set_index("Marca").loc["TEC School of English", "Nivel"].lower() == "contexto"
    nombres = {c["nombre"] for c in client.get(f"/api/projects/{pid}/market/discovered").json()["candidatas"]}
    assert not nombres & {"TEC School of English", "GoStudent"}


def test_no_se_puede_anadir_algo_que_no_es_candidata(client):
    pid = _proyecto_con_estudio(client)
    r = client.post(f"/api/projects/{pid}/market/discovered/add", json={"nombres": ["Marca inventada"]})
    assert r.status_code == 422 and r.json()["error"]["code"] == "candidatas_no_validas"


def test_el_cambio_de_marcas_recalcula_desde_la_deteccion_y_el_contrato_acepta_market(client):
    pid = _proyecto_con_estudio(client)
    r = client.get(f"/api/projects/{pid}/invalidation?cambio=marcas")
    assert r.status_code == 200 and r.json()["pasos"][:3] == ["detect", "judge", "metrics"]
    assert client.get(f"/api/projects/{pid}/invalidation?cambio=market").status_code == 200  # el nombre del contrato
    assert client.get(f"/api/projects/{pid}/invalidation?cambio=findings").status_code == 200


def test_el_filtro_con_el_modelo_se_hace_una_sola_vez_y_se_cachea(client, fake_openrouter):
    import json

    import requests

    pid = _proyecto_con_estudio(client)
    primera = client.get(f"/api/projects/{pid}/market/discovered").json()
    segunda = client.get(f"/api/projects/{pid}/market/discovered").json()
    assert primera == segunda and primera["aviso"] is None and primera["candidatas"]
    nombres = {c["nombre"] for c in primera["candidatas"]}
    assert "Recursos" not in nombres and "TEC School of English" in nombres
    peticiones = requests.get(f"{fake_openrouter}/_requests", timeout=5).json()["peticiones"]
    assert sum("Filtra las marcas candidatas" in json.dumps(p, ensure_ascii=False) for p in peticiones) == 1  # la segunda sale de la caché


def test_si_falla_el_modelo_la_api_avisa_y_devuelve_la_lista_automatica(client, fake_openrouter, monkeypatch):
    pid = _proyecto_con_estudio(client)
    monkeypatch.setenv("FAKE_OR_FAIL", "402")
    r = client.get(f"/api/projects/{pid}/market/discovered").json()
    assert r["aviso"] and r["candidatas"]


def test_las_instituciones_publicas_se_marcan_como_alternativas(client, fake_openrouter):
    pid = _proyecto_con_estudio(client)
    cand = {c["nombre"]: c for c in client.get(f"/api/projects/{pid}/market/discovered").json()["candidatas"]}
    assert cand["TEC School of English"]["institucion_publica"] is False
    publicas = [n for n, c in cand.items() if c["institucion_publica"]]
    assert all("oficial" in n.lower() or "universidad" in n.lower() for n in publicas)


def test_el_mercado_no_expone_la_lista_heuristica_sin_filtrar(client, fake_openrouter):
    import json

    pid = _proyecto_con_estudio(client)
    run = deps._store.run_dir(pid)
    run.mkdir(parents=True, exist_ok=True)
    sucio = {"marcas": [{"nombre": "Academia Lingua Turia", "rol": "marca_brief", "declarada_en_brief": True, "detectada_en_datos": False, "tasa_aparicion_espontanea": 0.0}],
             "no_declaradas_relevantes": [], "aprobado_por_humano": False,
             "discrepancias_brief": ["El líder real es X.", "Se han detectado 594 marcas candidatas fuera de catálogo: A favor, Ambiente, Atención al cliente."]}
    (run / "market.json").write_text(json.dumps(sucio, ensure_ascii=False), encoding="utf-8")
    (run / "market_extra.json").write_text(json.dumps({"candidatas": ["A favor", "Ambiente"]}), encoding="utf-8")
    deps._store.patch_state(pid, steps={"market": "done"})
    m = client.get(f"/api/projects/{pid}/market").json()
    assert m["discrepancias_brief"] == ["El líder real es X."] and m["candidatas_no_catalogadas"] == []
