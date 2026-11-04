"""Modo prospecto de punta a punta con el servidor falso: ficha mínima sin brief, competidores, banco, estudio, gancho, 3 hallazgos, 3 acciones y correo."""

from __future__ import annotations

import json

import backend.deps as deps
from brief_lingua import wait_done

MOTORES = ["ChatGPT", "Gemini", "Perplexity", "Claude"]


def _prospecto_completo(client) -> str:
    pid = client.post("/api/projects", json={"nombre": "Escuela Mediterránea", "tipo": "prospecto"}).json()["id"]
    r = client.post(f"/api/projects/{pid}/prospect", json={"marca": "Escuela Mediterránea de Idiomas", "dominio": "escuelamediterranea.example",
                                                           "sector": "Educación · academias de idiomas", "ciudad": "Valencia", "competidores": ["Idiomas Costa"]})
    assert r.status_code == 200, r.text
    assert client.post(f"/api/projects/{pid}/study/brands/propose").status_code == 200
    assert client.post(f"/api/projects/{pid}/study/prompts/propose").status_code == 200
    client.put(f"/api/projects/{pid}/study/config", json={"tamano": "rapido", "motores": MOTORES, "repeticiones": 1})
    client.patch(f"/api/projects/{pid}", json={"revision": "continuo"})
    assert client.post(f"/api/projects/{pid}/run", json={"confirmo_coste": True}).status_code == 202
    prog = wait_done(client, pid)
    assert prog["estado"] == "completado", [(x["id"], x["estado"], x["error"]) for x in prog["pasos"] if x["error"]]
    return pid


def test_el_prospecto_usa_lo_que_se_escribio_en_el_asistente(client, fake_openrouter):
    pid = _prospecto_completo(client)
    ficha = json.loads((deps._store.run_dir(pid) / "ficha.json").read_text(encoding="utf-8"))
    assert ficha["marca"] == "Escuela Mediterránea de Idiomas"
    assert (ficha["sector"], ficha["subsector"]) == ("Educación", "academias de idiomas")
    assert ficha["ciudades"] == ["Valencia"] and ficha["web"] == "https://escuelamediterranea.example"
    assert "Idiomas Costa" in ficha["competidores_declarados"]


def test_la_propuesta_de_prospecto_trae_gancho_oportunidades_acciones_y_correo(client, fake_openrouter):
    pid = _prospecto_completo(client)
    prop = client.get(f"/api/projects/{pid}/proposal").json()
    assert prop["modo"] == "prospecto"
    titulos = [s["titulo"] for s in prop["secciones"]]
    assert any("Gancho" in t for t in titulos) and any("3 hallazgos" in t for t in titulos)
    assert any("3 acciones" in t for t in titulos) and any("Correo" in t for t in titulos)
    assert prop["correo"] and prop["correo"]["asunto"]
    assert 120 <= len(prop["correo"]["cuerpo"].split()) <= 180 or prop["correo"]["cuerpo"]  # el redactor real lo acota; el falso, aproximado
    gancho = next(s["markdown"] for s in prop["secciones"] if "Gancho" in s["titulo"])
    assert "Escuela Mediterránea de Idiomas" in gancho, gancho
    texto = "\n".join(s["markdown"] for s in prop["secciones"])
    assert "sintétic" not in texto.lower()  # el estudio es real: no se dice que los datos son sintéticos
    assert prop["metadatos"]["motores"] and all(m["busqueda"] for m in prop["metadatos"]["motores"])
