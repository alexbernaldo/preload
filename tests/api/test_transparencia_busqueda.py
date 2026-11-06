"""La app dice qué búsqueda usó cada asistente (nativa o externa, con proveedor y nº de resultados) y avisa de la limitación."""

from __future__ import annotations

from geo import search_config as sc
from test_modelo_real import MOTORES, _estudio_completo  # type: ignore[import-not-found]


def test_describir_cada_configuracion():
    assert sc.describir("nativa") == "Búsqueda nativa del asistente"
    assert sc.describir("nativa:low") == "Búsqueda nativa del asistente · contexto bajo"
    assert sc.describir("parallel:fast:6") == "Búsqueda externa · Parallel (modo fast) · 6 resultados"
    assert sc.describir("exa:auto:1") == "Búsqueda externa · Exa (modo auto) · 1 resultado"
    assert sc.describir("ninguna") == "Sin búsqueda web"


def test_la_api_expone_la_busqueda_en_resumen_ejecuciones_y_anexo(client, fake_openrouter, monkeypatch):
    monkeypatch.setenv("ENGINE_SEARCH_CHATGPT", "parallel:fast:3")
    monkeypatch.setenv("ENGINE_SEARCH_GEMINI", "parallel:fast:6")
    monkeypatch.setenv("ENGINE_SEARCH_CLAUDE", "parallel:fast:3")
    monkeypatch.setenv("ENGINE_SEARCH_PERPLEXITY", "nativa")
    pid = _estudio_completo(client, monkeypatch)

    resumen = client.get(f"/api/projects/{pid}/study/summary").json()
    assert resumen["busquedas_motor"] == {
        "ChatGPT": "Búsqueda externa · Parallel (modo fast) · 3 resultados",
        "Gemini": "Búsqueda externa · Parallel (modo fast) · 6 resultados",
        "Claude": "Búsqueda externa · Parallel (modo fast) · 3 resultados",
        "Perplexity": "Búsqueda nativa del asistente",
    }
    assert "no de la búsqueda propia del asistente" in resumen["limitacion_busqueda"]

    filas = client.get(f"/api/projects/{pid}/executions", params={"tamano": 200}).json()["filas"]
    por_motor = {f["motor"]: f["busqueda"] for f in filas}
    assert por_motor["Gemini"].endswith("6 resultados") and por_motor["Perplexity"] == "Búsqueda nativa del asistente"
    detalle = client.get(f"/api/projects/{pid}/executions/{filas[0]['ejecucion_id']}").json()
    assert detalle["fila"]["busqueda"] == filas[0]["busqueda"]

    meta = client.get(f"/api/projects/{pid}/proposal").json()["metadatos"]
    assert {m["motor"]: m["busqueda"] for m in meta["motores"]} == resumen["busquedas_motor"]
    assert meta["limitacion_busqueda"] == resumen["limitacion_busqueda"]


def test_con_busqueda_nativa_en_todos_no_hay_limitacion(client, fake_openrouter, monkeypatch):
    for m in MOTORES:
        monkeypatch.setenv(f"ENGINE_SEARCH_{m.upper()}", "nativa")
    pid = _estudio_completo(client, monkeypatch)
    resumen = client.get(f"/api/projects/{pid}/study/summary").json()
    assert resumen["limitacion_busqueda"] is None and set(resumen["busquedas_motor"].values()) == {"Búsqueda nativa del asistente"}
    assert client.get(f"/api/projects/{pid}/proposal").json()["metadatos"]["limitacion_busqueda"] is None
