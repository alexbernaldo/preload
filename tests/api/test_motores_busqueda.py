"""Búsqueda web configurable por motor, tope de tokens, respuestas cortadas, caché y enlaces de Gemini (servidor falso, sin red)."""

from __future__ import annotations

import json

import pytest
import requests

import geo.engines.openrouter_engine as eng
import geo.search_config as sc

PROMPT = "¿Qué academia de idiomas elegir en Valencia?"


def _peticiones(base: str) -> list[dict]:
    return requests.get(f"{base}/_requests", timeout=5).json()["peticiones"]


# ------------------------------------------------------------------ configuración de búsqueda


@pytest.mark.parametrize("spec,canonico,payload", [
    ("parallel:fast:3", "parallel:fast:3", {"plugins": [{"id": "web", "engine": "parallel", "mode": "fast", "max_results": 3}]}),
    ("EXA:3", "exa:3", {"plugins": [{"id": "web", "engine": "exa", "max_results": 3}]}),
    ("native", "nativa", {"plugins": [{"id": "web", "engine": "native"}]}),
    ("nativa:low", "nativa:low", {"plugins": [{"id": "web", "engine": "native"}], "web_search_options": {"search_context_size": "low"}}),
    ("ninguna", "ninguna", {}),
    ("", "nativa", {"plugins": [{"id": "web", "engine": "native"}]}),
    ("inventado:9", "nativa", {"plugins": [{"id": "web", "engine": "native"}]}),
])
def test_interpretacion_de_la_busqueda(spec, canonico, payload):
    b = sc.parse(spec)
    assert str(b) == canonico and sc.payload(b) == payload


def test_el_precio_de_la_busqueda_sale_de_la_documentacion():
    assert sc.precio_busqueda_usd(sc.parse("parallel:fast:3"), None) == 0.001
    assert sc.precio_busqueda_usd(sc.parse("exa:auto:3"), None) == 0.007
    assert sc.precio_busqueda_usd(sc.parse("exa:auto:12"), None) == pytest.approx(0.009)  # +0,001 por resultado a partir del 11
    assert sc.precio_busqueda_usd(sc.parse("nativa"), 0.01) == pytest.approx(0.03)  # ~3 búsquedas nativas por consulta
    assert sc.precio_busqueda_usd(sc.parse("ninguna"), 0.01) == 0
    assert sc.tokens_entrada_estimados(sc.parse("parallel:fast:3")) < sc.tokens_entrada_estimados(sc.parse("nativa")) / 5


def test_cada_motor_envia_su_configuracion_de_busqueda_y_su_tope(fake_openrouter, monkeypatch):
    monkeypatch.setenv("ENGINE_SEARCH_CHATGPT", "parallel:fast:3")
    monkeypatch.setenv("ENGINE_SEARCH_GEMINI", "nativa:low")
    monkeypatch.setenv("ENGINE_SEARCH_CLAUDE", "ninguna")
    monkeypatch.setenv("ENGINE_MAX_TOKENS", "2500")
    monkeypatch.setenv("ENGINE_MAX_TOKENS_GEMINI", "4500")
    for motor in ("ChatGPT", "Gemini", "Claude", "Perplexity"):
        eng.run(motor, PROMPT, 1, use_cache=False)
    chatgpt, gemini, claude, perplexity = _peticiones(fake_openrouter)
    assert chatgpt["plugins"] == [{"id": "web", "engine": "parallel", "mode": "fast", "max_results": 3}] and chatgpt["max_tokens"] == 2500
    assert gemini["plugins"] == [{"id": "web", "engine": "native"}] and gemini["web_search_options"] == {"search_context_size": "low"}
    assert gemini["max_tokens"] == 4500
    assert "plugins" not in claude and "web_search_options" not in claude  # sin búsqueda
    assert "plugins" not in perplexity  # sonar ya busca por sí mismo


def test_los_ajustes_por_defecto_son_los_baratos(monkeypatch):
    for k in ("ENGINE_SEARCH_CHATGPT", "ENGINE_SEARCH_PERPLEXITY", "ENGINE_MAX_TOKENS", "ENGINE_MAX_TOKENS_GEMINI", "ENGINE_MAX_TOKENS_CLAUDE"):
        monkeypatch.delenv(k, raising=False)
    assert eng.engine_search("ChatGPT") == sc.parse("parallel:fast:3") and eng.engine_search("Perplexity") == sc.parse("nativa")
    assert eng.engine_max_tokens("Gemini") == 4000 and eng.engine_max_tokens("Claude") == 3000


# ------------------------------------------------------------------ caché y respuestas cortadas


def test_la_cache_distingue_el_tope_de_tokens_y_la_busqueda(fake_openrouter, monkeypatch):
    a = eng.run("ChatGPT", PROMPT, 1)
    assert not a.cached and eng.run("ChatGPT", PROMPT, 1).cached
    monkeypatch.setenv("ENGINE_MAX_TOKENS", "3500")
    assert not eng.run("ChatGPT", PROMPT, 1).cached  # otro tope: no reutiliza la respuesta vieja
    monkeypatch.setenv("ENGINE_SEARCH_CHATGPT", "exa:3")
    assert not eng.run("ChatGPT", PROMPT, 1).cached  # otra búsqueda: tampoco
    assert eng.run("ChatGPT", PROMPT, 1).cached
    claves = {eng._cache_file("ChatGPT", "m", 1, PROMPT, None, max_tokens=t, busqueda=b) for t in (1, 2) for b in ("a", "b")}
    assert len(claves) == 4


def test_una_respuesta_cortada_por_longitud_se_marca_y_no_se_cachea(fake_openrouter, monkeypatch):
    monkeypatch.setenv("FAKE_OR_FINISH", "length")
    r = eng.run("ChatGPT", PROMPT, 1)
    assert r.truncada and r.finish_reason == "length" and r.busqueda == "parallel:fast:3" and r.max_tokens == 3000
    again = eng.run("ChatGPT", PROMPT, 1)
    assert not again.cached and again.truncada  # no estaba en caché: se vuelve a pedir
    monkeypatch.delenv("FAKE_OR_FINISH")
    ok = eng.run("ChatGPT", PROMPT, 1)
    assert not ok.truncada and ok.finish_reason == "stop" and not ok.cached
    assert eng.run("ChatGPT", PROMPT, 1).cached  # la completa sí se reutiliza


def test_las_truncadas_quedan_en_los_metadatos_del_estudio(fake_openrouter, monkeypatch, tmp_path):
    from geo.schemas import FichaMarca, Prompt
    from geo.study.brands import MarcaPropuesta
    from geo.study.runner import StudyConfig, run_study

    monkeypatch.setenv("FAKE_OR_FINISH", "length")
    ficha = FichaMarca(marca="Academia Lingua Turia", sector="Academias de idiomas", objetivo_principal="x", ciudades=["Valencia"])
    marcas = [MarcaPropuesta(nombre="Academia Lingua Turia", nivel="foco", rol="MARCA DEL BRIEF", dominio="lt.example"),
              MarcaPropuesta(nombre="Escuela Babel", nivel="foco", rol="competidor declarado", dominio="babel.example")]
    banco = [Prompt(prompt_id="ACA-DG-01", familia="Descubrimiento genérico", intencion="Descubrimiento", prioridad="P1", uso="Publicable",
                    instanciacion="generico", plantilla="¿Qué academia de idiomas elegir?")]
    res = run_study(banco, marcas, ficha, StudyConfig(tamano="rapido", motores=["ChatGPT", "Claude"], repeticiones=1), tmp_path, reference=False)
    assert res.truncadas == 2
    meta = [json.loads(x) for x in (tmp_path / "ejecuciones_meta.jsonl").read_text(encoding="utf-8").splitlines()]
    assert all(m["truncada"] and m["finish_reason"] == "length" and m["busqueda"] == "parallel:fast:3" and m["max_tokens"] == 3000 for m in meta)
    assert all("usage" in m for m in meta)


# ------------------------------------------------------------------ enlaces de redirección de Gemini


def test_los_enlaces_de_gemini_se_resuelven_por_el_titulo(fake_openrouter, monkeypatch):
    monkeypatch.setenv("FAKE_OR_VERTEX", "1")
    r = eng.run("Gemini", PROMPT, 1, use_cache=False)
    assert r.urls and not any("vertexaisearch" in u for u in r.urls)
    assert r.dominios and all("vertexaisearch" not in d and "." in d for d in r.dominios)


def test_sin_titulo_se_sigue_la_redireccion_con_head_y_si_falla_no_cuenta(fake_openrouter, monkeypatch):
    monkeypatch.setenv("FAKE_OR_VERTEX", "sin_titulo")
    eng._destinos.clear()
    llamadas: list[str] = []

    def head(url, **kw):
        llamadas.append(url)
        return type("R", (), {"url": "https://aipidiomas.es/cambridge" if url.endswith("/0") else url})()

    monkeypatch.setattr(eng.requests, "head", head)
    r = eng.run("Gemini", PROMPT, 1, use_cache=False)
    assert llamadas and "https://aipidiomas.es/cambridge" in r.urls
    assert not any("vertexaisearch" in u for u in r.urls) and all("vertexaisearch" not in d for d in r.dominios)  # las no resueltas se descartan

    def head_roto(url, **kw):
        raise requests.ConnectionError("sin red")

    eng._destinos.clear()
    monkeypatch.setattr(eng.requests, "head", head_roto)
    r2 = eng.run("Gemini", PROMPT, 1, use_cache=False)
    assert not any("vertexaisearch" in u for u in r2.urls) and not any("vertexaisearch" in d for d in r2.dominios)


def test_resolver_redirecciones_sin_tocar_el_resto(monkeypatch):
    monkeypatch.setattr(eng.requests, "head", lambda *a, **k: (_ for _ in ()).throw(requests.ConnectionError("sin red")))
    eng._destinos.clear()
    urls = ["https://a.example/x", "https://vertexaisearch.cloud.google.com/grounding-api-redirect/1", "https://a.example/x"]
    out = eng.resolver_redirecciones(urls, {urls[1]: "www.Ejemplo.ES"})
    assert out == ["https://a.example/x", "https://ejemplo.es/"]
    assert eng.resolver_redirecciones([urls[1]], {urls[1]: "Título de una página con espacios"}) == []  # no es un dominio y no hay red


# ------------------------------------------------------------------ respuestas vacías


def test_una_respuesta_vacia_no_se_cachea_y_cuenta_como_fallo(fake_openrouter, monkeypatch, tmp_path):
    from geo import openrouter as orc

    monkeypatch.setenv("FAKE_OR_EMPTY", "1")
    with pytest.raises(orc.OpenRouterError, match="Respuesta vacía") as exc:
        eng.run("Gemini", PROMPT, 1)
    assert exc.value.retryable and "tool_calls" in str(exc.value)
    assert not list((eng.CACHE_DIR / "engines").glob("or_*.json"))  # nada en la caché
    assert eng.run("ChatGPT", PROMPT, 1).texto  # el resto de motores no se ven afectados
    monkeypatch.delenv("FAKE_OR_EMPTY")
    assert eng.run("Gemini", PROMPT, 1).texto  # y al funcionar de nuevo se obtiene y se cachea


def test_el_estudio_no_da_por_buena_una_tanda_con_muchas_respuestas_vacias(fake_openrouter, monkeypatch, tmp_path):
    from geo.schemas import FichaMarca, Prompt
    from geo.study.brands import MarcaPropuesta
    from geo.study.runner import StudyConfig, StudyFailedError, run_study

    monkeypatch.setenv("FAKE_OR_EMPTY", "1")
    ficha = FichaMarca(marca="Academia Lingua Turia", sector="Academias de idiomas", objetivo_principal="x", ciudades=["Valencia"])
    marcas = [MarcaPropuesta(nombre="Academia Lingua Turia", nivel="foco", rol="MARCA DEL BRIEF", dominio="lt.example"),
              MarcaPropuesta(nombre="Escuela Babel", nivel="foco", rol="competidor declarado", dominio="babel.example")]
    banco = [Prompt(prompt_id=f"ACA-DG-0{i}", familia="Descubrimiento genérico", intencion="Descubrimiento", prioridad="P1", uso="Publicable",
                    instanciacion="generico", plantilla=f"¿Qué academia de idiomas elegir? ({i})") for i in range(1, 6)]
    with pytest.raises(StudyFailedError, match="Fallaron 5 de 20"):  # Gemini vacío = 25 %: supera el 20 % permitido
        run_study(banco, marcas, ficha, StudyConfig(tamano="rapido", motores=["ChatGPT", "Gemini", "Claude", "Perplexity"], repeticiones=1),
                  tmp_path, reference=False)


# ------------------------------------------------------------------ ajustes y estimación


def test_la_busqueda_se_configura_desde_ajustes(client, tmp_path, monkeypatch):
    import geo.settings as gs

    monkeypatch.setattr(gs, "ENV_PATH", tmp_path / ".env")
    for k in ("ENGINE_SEARCH_CHATGPT", "ENGINE_SEARCH_PERPLEXITY", "ENGINE_SEARCH_GEMINI"):
        monkeypatch.delenv(k, raising=False)
    s = client.get("/api/settings").json()
    assert s["busqueda"]["chatgpt"] == "parallel:fast:3" and s["busqueda"]["perplexity"] == "nativa"
    r = client.put("/api/settings", json={"busqueda": {"chatgpt": "EXA:4", "gemini": "native:LOW", "perplexity": "ninguna"}}).json()
    assert r["busqueda"]["chatgpt"] == "exa:4" and r["busqueda"]["gemini"] == "nativa:low"
    assert eng.engine_search("ChatGPT") == sc.parse("exa:4")


def test_la_estimacion_refleja_la_busqueda_configurada(monkeypatch):
    from geo.study.runner import consulta_estimada

    monkeypatch.setenv("ENGINE_SEARCH_CLAUDE", "nativa")
    nativa = consulta_estimada("Claude")
    monkeypatch.setenv("ENGINE_SEARCH_CLAUDE", "parallel:fast:3")
    barata = consulta_estimada("Claude")
    assert nativa[0] > 20000 and barata[0] < 5000  # los resultados se suman a la entrada
    assert nativa[2] == pytest.approx(0.03) and barata[2] == pytest.approx(0.001)
    assert consulta_estimada("Perplexity")[0] == 200
