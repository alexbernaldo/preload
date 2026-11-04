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
