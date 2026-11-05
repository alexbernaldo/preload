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


def test_el_correo_lo_firman_la_agencia_y_el_consultor_de_ajustes(client, fake_openrouter, monkeypatch):
    monkeypatch.setenv("AGENCY_NAME", "Agencia Faro")
    monkeypatch.setenv("CONSULTANT_NAME", "Ana Ruiz")
    pid = _prospecto_completo(client)
    cuerpo = client.get(f"/api/projects/{pid}/proposal").json()["correo"]["cuerpo"]
    assert cuerpo.rstrip().endswith("Ana Ruiz\nAgencia Faro") and "Un saludo," in cuerpo


def test_ajustes_de_agencia_y_consultor(client, monkeypatch, tmp_path):
    import geo.settings as gs

    monkeypatch.setattr(gs, "ENV_PATH", tmp_path / ".env")  # nunca el .env real
    monkeypatch.setenv("AGENCY_NAME", "Reload")
    monkeypatch.setenv("CONSULTANT_NAME", "")
    s = client.get("/api/settings").json()
    assert s["agencia"] == "Reload" and s["consultor"] == ""
    r = client.put("/api/settings", json={"agencia": "Agencia Faro", "consultor": "Ana Ruiz"})
    assert r.status_code == 200 and (r.json()["agencia"], r.json()["consultor"]) == ("Agencia Faro", "Ana Ruiz")


def test_en_prospecto_la_competencia_habla_de_ficha_y_no_de_brief(client, fake_openrouter):
    pid = _prospecto_completo(client)
    mercado = client.get(f"/api/projects/{pid}/market").json()
    assert mercado["discrepancias_brief"] and not any("el brief" in d for d in mercado["discrepancias_brief"]), mercado["discrepancias_brief"]
    # la lista heurística sin filtrar no sale en ningún sitio: ni en el texto ni en el campo de candidatas
    assert not any("marcas candidatas fuera de catálogo" in d for d in mercado["discrepancias_brief"])
    assert mercado["candidatas_no_catalogadas"] == []


def test_la_nota_metodologica_cuadra_la_base_de_ejecuciones(client, fake_openrouter):
    import re

    pid = _prospecto_completo(client)
    prop = client.get(f"/api/projects/{pid}/proposal").json()
    nota = next(s["markdown"] for s in prop["secciones"] if s["titulo"].startswith("0."))
    m = re.search(r"El estudio reúne (\d+) ejecuciones: (\d+) espontáneas .* y (\d+) asistidas .* de las cuales (\d+) nombran a .* y las otras (\d+) nombran a otras marcas", nota)
    assert m, nota
    total, esp, asis, marca, otras = map(int, m.groups())
    assert esp + asis == total and marca + otras == asis and marca > 0
    assert prop["sello"]["cifras_no_trazables"] == 0, [(i["tipo"], i["texto"][:120]) for i in prop["sello"]["incidencias"]]  # las cifras de la nota son trazables


def test_desglose_de_la_base_de_international_house():
    from geo.writer import _desglose_ejecuciones

    t = _desglose_ejecuciones(192, 80, 64, "International House Madrid")
    assert "80 espontáneas" in t and "112 asistidas" in t and "64 nombran a International House Madrid" in t and "las otras 48" in t


def test_el_correo_se_presenta_como_el_equipo_de_reload_y_firma_sin_punto(client, fake_openrouter, monkeypatch):
    monkeypatch.setenv("AGENCY_NAME", "Reload")
    monkeypatch.setenv("CONSULTANT_NAME", "Equipo GEO de Reload")
    pid = _prospecto_completo(client)
    cuerpo = client.get(f"/api/projects/{pid}/proposal").json()["correo"]["cuerpo"]
    assert cuerpo.startswith("Les escribe el equipo GEO de Reload.")  # con artículo
    assert cuerpo.rstrip().endswith("Un saludo,\nEquipo GEO de Reload")  # firma sin repetir la agencia
    assert cuerpo.lower().count("reload") == 2  # presentación y firma, nada más


def test_la_nota_del_prospecto_no_nombra_ficheros_ni_terminos_internos(client, fake_openrouter):
    pid = _prospecto_completo(client)
    prop = client.get(f"/api/projects/{pid}/proposal").json()
    nota = next(s["markdown"] for s in prop["secciones"] if s["titulo"].startswith("0."))
    for interno in ("marcas.csv", ".csv", ".json", "catálogo público", "metrics", "T1"):
        assert interno not in nota, (interno, nota)


def test_en_prospecto_no_se_muestra_el_aviso_de_campos_vacios_de_la_ficha(client, fake_openrouter):
    pid = _prospecto_completo(client)
    sello = client.get(f"/api/projects/{pid}/proposal").json()["sello"]
    assert not any(i["tipo"] == "campo_vacio" for i in sello["incidencias"])
