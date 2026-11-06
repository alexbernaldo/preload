"""Fase 2 · fiabilidad: claves de caché, Retry-After, errores visibles y reintentables, validación de modelos."""

from __future__ import annotations

import time
from types import SimpleNamespace

import pytest
import requests

import backend.deps as deps
from brief_lingua import BRIEF, wait_done

MOTORES = ["ChatGPT", "Gemini", "Perplexity", "Claude"]


def _preparar(client, revision: str = "pausas") -> str:
    pid = client.post("/api/projects", json={"nombre": "Lingua Turia", "tipo": "cliente"}).json()["id"]
    client.post(f"/api/projects/{pid}/brief", json={"texto": BRIEF})
    assert client.post(f"/api/projects/{pid}/study/brands/propose").status_code == 200
    assert client.post(f"/api/projects/{pid}/study/prompts/propose").status_code == 200
    assert client.put(f"/api/projects/{pid}/study/config", json={"tamano": "rapido", "motores": MOTORES, "repeticiones": 1}).status_code == 200
    client.patch(f"/api/projects/{pid}", json={"revision": revision})
    return pid


# ------------------------------------------------------------------ cachés


def test_cache_de_motores_distingue_el_motor(fake_openrouter):
    import geo.engines.openrouter_engine as eng

    a = eng.run("ChatGPT", "¿Qué academia elegir?", 1, model="fake/model")
    b = eng.run("Gemini", "¿Qué academia elegir?", 1, model="fake/model")
    assert not a.cached and not b.cached  # mismo modelo y mismo prompt: cada motor hace su propia llamada
    assert eng.run("ChatGPT", "¿Qué academia elegir?", 1, model="fake/model").cached
    assert eng.run("Gemini", "¿Qué academia elegir?", 1, model="fake/model").cached
    assert eng._cache_file("ChatGPT", "m", 1, "p", None) != eng._cache_file("Gemini", "m", 1, "p", None)


def test_cache_del_juez_incluye_el_texto(monkeypatch):
    import geo.judge_llm as jl

    claves: list[str] = []
    monkeypatch.setattr(jl, "complete_json", lambda **kw: claves.append(kw["cache_key"]) or jl.JuicioEjecucion(juicios=[]))
    marca = SimpleNamespace(dominio="a.example")
    fila = [{"marca": "A", "posicion": 1, "fragmento": "x"}]
    for texto in ("Respuesta uno con A.", "Respuesta distinta con A."):
        jl._judge_one("EJ-0001", fila, {"respuesta": texto, "fuentes": []}, {"A": marca}, {}, "sys", "mock", None, True)
    assert claves[0] != claves[1] and claves[0].startswith("judge_v1|EJ-0001|")


def test_propuesta_de_marcas_se_cachea(fake_openrouter, tmp_path):
    import geo.llm as llm
    from geo.schemas import FichaMarca
    from geo.study.brands import propose_brands

    ficha = FichaMarca(marca="Academia Lingua Turia", web="https://www.linguaturia.example", sector="Academias de idiomas",
                       objetivo_principal="Ser recomendada", competidores_declarados=["Escuela Babel"])
    primera = propose_brands(ficha, study_dir=tmp_path / "s1", write=True)
    llamadas = llm.get_llm_stats()["calls"]
    assert llamadas >= 1
    segunda = propose_brands(ficha, study_dir=tmp_path / "s2", write=True)
    assert llm.get_llm_stats()["calls"] == llamadas  # sin llamadas nuevas
    assert [m.nombre for m in primera.marcas] == [m.nombre for m in segunda.marcas]
    propose_brands(ficha, study_dir=tmp_path / "s3", write=True, use_cache=False)
    assert llm.get_llm_stats()["calls"] == llamadas + 1


# ------------------------------------------------------------------ cliente de OpenRouter


def _resp(status: int, body: dict, headers: dict | None = None) -> requests.Response:
    r = requests.Response()
    r.status_code = status
    r._content = __import__("json").dumps(body).encode()
    r.headers.update(headers or {})
    return r


def test_429_respeta_retry_after(monkeypatch):
    import geo.openrouter as orc

    respuestas = [_resp(429, {"error": {"message": "slow down"}}, {"Retry-After": "7"}),
                  _resp(200, {"choices": [{"message": {"content": "hola"}}], "model": "m"})]
    esperas: list[float] = []
    monkeypatch.setattr(orc.requests, "post", lambda *a, **k: respuestas.pop(0))
    monkeypatch.setattr(orc.time, "sleep", lambda s: esperas.append(s))
    assert orc.chat([{"role": "user", "content": "x"}], model="m", api_key="k").text == "hola"
    assert esperas == [7.0]


def test_retry_after_se_limita_y_sin_cabecera_hay_espera_exponencial(monkeypatch):
    import geo.openrouter as orc

    assert orc._wait_seconds(_resp(429, {}, {"Retry-After": "9999"}), 0) == orc.MAX_RETRY_AFTER_S
    assert orc._wait_seconds(_resp(429, {}), 2) == 4.0
    assert orc._wait_seconds(_resp(429, {}, {"Retry-After": "no-es-un-numero"}), 1) == 2.0
    assert orc._wait_seconds(None, 0) == 1.0


def test_402_da_un_mensaje_explicito_y_no_se_reintenta(monkeypatch):
    import geo.openrouter as orc

    llamadas: list[int] = []
    monkeypatch.setattr(orc.requests, "post", lambda *a, **k: llamadas.append(1) or _resp(402, {"error": {"message": "no credits"}}))
    with pytest.raises(orc.OpenRouterError) as exc:
        orc.chat([{"role": "user", "content": "x"}], model="m", api_key="k")
    assert exc.value.status == 402 and not exc.value.retryable
    assert "Sin saldo en OpenRouter" in str(exc.value) and "openrouter.ai/settings/credits" in str(exc.value)
    assert len(llamadas) == 1


# ------------------------------------------------------------------ pasos LLM: error visible y reintento


def test_un_paso_que_falla_queda_en_error_visible_y_se_reanuda(client, fake_openrouter, monkeypatch):
    pid = _preparar(client)
    assert client.post(f"/api/projects/{pid}/run", json={"confirmo_coste": True}).status_code == 202
    previo = wait_done(client, pid)
    assert previo["estado"] == "esperando_revision", previo  # estudio hecho; parado en la ficha

    cola = deps._bus.subscribe(pid)
    monkeypatch.setenv("FAKE_OR_FAIL", "402")  # se agota el saldo justo al empezar el juez
    assert client.post(f"/api/projects/{pid}/checkpoints/0/approve", json={}).status_code == 200
    prog = wait_done(client, pid)
    assert prog["estado"] == "error", prog
    pasos = {p["id"]: p for p in prog["pasos"]}
    assert pasos["judge"]["estado"] == "error" and "saldo" in (pasos["judge"]["error"] or "").lower(), pasos["judge"]
    assert pasos["detect"]["estado"] == "hecho", pasos["detect"]  # lo anterior se conserva
    eventos = []
    while not cola.empty():
        eventos.append(cola.get_nowait())
    assert any(e == "step" and d.get("paso") == "judge" and d.get("estado") == "error" and "saldo" in d.get("error", "").lower() for e, d in eventos), eventos
    assert any(e == "done" and d.get("estado") == "error" for e, d in eventos), eventos
    assert not (deps._store.read_state(pid).get("degradados") or {}), deps._store.read_state(pid)  # nada marcado como «hecho automático»

    monkeypatch.delenv("FAKE_OR_FAIL")
    assert client.post(f"/api/projects/{pid}/run/resume", json={"confirmo_coste": True}).status_code == 202
    prog = wait_done(client, pid)
    assert prog["estado"] == "esperando_revision", prog["estado"]  # sigue hasta el siguiente punto de control
    assert {p["id"]: p["estado"] for p in prog["pasos"]}["judge"] == "hecho", prog


def test_el_respaldo_simulado_solo_existe_con_el_proveedor_mock(monkeypatch, tmp_path):
    """Con `mock` un fallo se absorbe; con un proveedor real se propaga (el paso queda en error)."""
    import geo.intake as intake
    import geo.reviewer as reviewer
    from geo.llm import LLMProviderError
    from geo.orchestrator import Run

    def falla(**_kw):
        raise LLMProviderError("sin respuesta")

    monkeypatch.setattr(intake, "complete_json", falla)
    monkeypatch.setattr(reviewer, "complete_json", falla)
    assert intake.load_brief(BRIEF, provider="mock")[0].marca == "Academia Lingua Turia"
    with pytest.raises(LLMProviderError):
        intake.load_brief(BRIEF, provider="openrouter")
    assert reviewer.compliance("Texto sin cifras.", provider="mock").incidencias == []
    with pytest.raises(LLMProviderError):
        reviewer.compliance("Texto sin cifras.", provider="openrouter")

    for proveedor, espera_respaldo in (("mock", True), ("openrouter", False)):
        run = Run(modo="cliente", provider=proveedor, run_id="r_" + proveedor, runs_root=tmp_path)
        usado: list[str] = []

        def paso():
            raise RuntimeError("falla el paso")

        salida = run.run_dir / "x.json"
        if espera_respaldo:
            run._run_tracked_step("intake", salida, "v", "h", paso, fallback_fn=lambda: usado.append("respaldo"))
            assert usado == ["respaldo"] and "intake" in run.state["degradados"]
        else:
            with pytest.raises(RuntimeError):
                run._run_tracked_step("intake", salida, "v", "h", paso, fallback_fn=lambda: usado.append("respaldo"))
            assert usado == [] and run.state["steps"]["intake"] == "error"


# ------------------------------------------------------------------ modelos


def test_modelos_inexistentes_se_ven_en_ajustes_y_bloquean_el_lanzamiento(client, fake_openrouter, monkeypatch):
    pid = _preparar(client)
    assert client.get("/api/settings").json()["modelos_inexistentes"] == []
    monkeypatch.setenv("LLM_MODEL", "no/existe-este-modelo")
    assert client.get("/api/settings").json()["modelos_inexistentes"] == ["no/existe-este-modelo"]
    r = client.post(f"/api/projects/{pid}/run", json={"confirmo_coste": True})
    assert r.status_code == 422 and r.json()["error"]["code"] == "modelos_inexistentes"
    assert "no/existe-este-modelo" in r.json()["error"]["message"]
    assert client.get(f"/api/projects/{pid}").json()["estado"] == "listo_para_lanzar"


def test_la_prueba_de_conexion_devuelve_latencia_y_gasto(client, fake_openrouter):
    r = client.post("/api/settings/test").json()
    assert r["ok"] is True, r
    assert isinstance(r["latencia_ms"], int) and r["latencia_ms"] >= 0
    assert r["limite_clave_usd"] == 10.0 and r["gasto_clave_usd"] == 0.0
    assert "correcta" in r["mensaje"]


def test_la_prueba_de_conexion_informa_del_fallo(client, fake_openrouter, monkeypatch):
    import geo.openrouter as orc

    def falla(*_a, **_k):
        raise orc.OpenRouterError("No se pudo consultar la clave", status=401)

    monkeypatch.setattr(orc, "key_info", falla)
    r = client.post("/api/settings/test").json()
    assert r["ok"] is False and "clave" in r["mensaje"].lower()


# ------------------------------------------------------------------ carrera entre sondeo y fin del trabajo


def test_reconcile_no_pisa_el_estado_final_de_un_trabajo_que_acaba(tmp_path):
    """Regresión: un sondeo que leyó «en_ejecucion» justo antes de terminar el hilo no debe marcarlo «interrumpido»."""
    import threading

    from backend.services.events import EventBus
    from backend.services.runner import JobRunner, _Job
    from backend.services.store import ProjectStore

    store = ProjectStore(tmp_path / "projects")
    runner = JobRunner(store, EventBus())
    pid = store.create("p", "cliente")["id"]
    store.update(pid, estado="en_ejecucion")
    fin = threading.Event()
    job = _Job(pid, "run", {})
    job.thread = threading.Thread(target=fin.wait, daemon=True)
    job.thread.start()
    runner._job = job

    leido, sigue = threading.Event(), threading.Event()
    require = store.require

    def require_lento(p):  # el sondeo ya tiene el estado antiguo y se detiene un instante
        r = dict(require(p))
        leido.set()
        sigue.wait(0.5)
        return r

    store.require = require_lento  # type: ignore[method-assign]
    sondeo = threading.Thread(target=runner.reconcile, args=(pid,))
    sondeo.start()
    assert leido.wait(2)
    with runner._lock:  # lo que hace `_finish`: estado final y fin del trabajo de forma atómica
        store.require = require  # type: ignore[method-assign]
        store.update(pid, estado="completado")
        fin.set()
        job.thread.join()
        runner._job = None
    sigue.set()
    sondeo.join()
    assert store.require(pid)["estado"] == "completado"


def test_progress_es_coherente_cuando_el_trabajo_acaba_durante_la_lectura(tmp_path):
    """Regresión: `progress` no debe informar «interrumpido» si el hilo termina entre leer el estado y mirar el hilo."""
    import threading

    from backend.services.events import EventBus
    from backend.services.runner import JobRunner, _Job
    from backend.services.store import ProjectStore

    store = ProjectStore(tmp_path / "projects")
    runner = JobRunner(store, EventBus())
    pid = store.create("p", "cliente")["id"]
    store.update(pid, estado="en_ejecucion")
    fin = threading.Event()
    job = _Job(pid, "run", {})
    job.thread = threading.Thread(target=fin.wait, daemon=True)
    job.thread.start()
    runner._job = job

    leido, sigue = threading.Event(), threading.Event()
    estados: list[str] = []
    require = store.require
    veces = {"n": 0}

    def require_lento(p):
        r = dict(require(p))
        veces["n"] += 1
        if veces["n"] == 2:  # 1.ª lectura: reconcile; 2.ª: la instantánea de progress, ya con el estado antiguo
            leido.set()
            sigue.wait(0.5)
        return r

    store.require = require_lento  # type: ignore[method-assign]
    lector = threading.Thread(target=lambda: estados.append(runner.progress(pid)["estado"]))
    lector.start()
    assert leido.wait(2)
    with runner._lock:  # `_finish`
        store.require = require  # type: ignore[method-assign]
        store.update(pid, estado="completado")
        fin.set()
        job.thread.join()
        runner._job = None
    sigue.set()
    lector.join()
    assert estados == ["en_ejecucion"] or estados == ["completado"], estados


# ------------------------------------------------------------------ cancelación del juez


def _juez_con_n_ejecuciones(n: int):
    import pandas as pd

    from geo.schemas import Marca

    marcas = [Marca(nombre="Marca A", nivel="foco", rol="MARCA DEL BRIEF", dominio="a.example", alias=[], es_marca_brief=True)]
    ejec = pd.DataFrame([{"ejecucion_id": f"EJ-{i:04d}", "respuesta": f"1. Marca A es una opción {i}.", "fuentes": []} for i in range(1, n + 1)])
    det = pd.DataFrame([{"ejecucion_id": f"EJ-{i:04d}", "marca": "Marca A", "aparece": 1, "posicion": 1, "peso_posicion": 3,
                         "fragmento": f"Marca A es una opción {i}."} for i in range(1, n + 1)])
    return det, ejec, marcas


def test_cancelar_el_juez_lo_detiene_y_conserva_lo_ya_evaluado(tmp_path, monkeypatch):
    import geo.judge_llm as jl
    import geo.llm as llm
    from geo.orchestrator import RunCancelled

    monkeypatch.setenv("LLM_PROVIDER", "mock")
    monkeypatch.setattr(llm, "CACHE_DIR", tmp_path / "cache")
    llm.reset_llm_stats()
    real = jl.complete_json

    def lento(**kw):
        time.sleep(0.05)
        return real(**kw)

    monkeypatch.setattr(jl, "complete_json", lento)
    det, ejec, marcas = _juez_con_n_ejecuciones(40)

    def al_primero(hechos, total):
        if hechos >= 2:
            raise RunCancelled()

    with pytest.raises(RunCancelled):
        jl.judge_llm(det, ejec, marcas, {}, provider="mock", on_progress=al_primero)
    evaluadas = llm.get_llm_stats()["calls"]
    assert 2 <= evaluadas < 40  # paró mucho antes de acabar
    assert len(list((tmp_path / "cache").glob("*.json"))) == evaluadas  # cada veredicto ya pagado quedó guardado

    # al reanudar solo se evalúa lo que faltaba
    llm.reset_llm_stats()
    monkeypatch.setattr(jl, "complete_json", real)
    df = jl.judge_llm(det, ejec, marcas, {}, provider="mock")
    stats = llm.get_llm_stats()
    assert len(df) == 40 and stats["cache_hits"] == evaluadas and stats["calls"] == 40 - evaluadas


def test_la_cancelacion_no_es_un_error_del_paso_ni_activa_el_respaldo(tmp_path):
    from geo.orchestrator import Run, RunCancelled

    for proveedor in ("mock", "openrouter"):
        run = Run(modo="cliente", provider=proveedor, run_id="c_" + proveedor, runs_root=tmp_path)
        usado: list[str] = []

        def paso():
            raise RunCancelled()

        with pytest.raises(RunCancelled):
            run._run_tracked_step("judge", run.run_dir / "x.parquet", "v", "h", paso, fallback_fn=lambda: usado.append("respaldo"))
        assert usado == [] and run.state["steps"].get("judge") != "error"


def test_cancelar_desde_la_api_durante_el_analisis(client, fake_openrouter, monkeypatch):
    """Cancelación de extremo a extremo: el trabajo queda «interrumpido» y se puede reanudar."""
    pid = _preparar(client, revision="continuo")
    monkeypatch.setenv("FAKE_OR_DELAY_MS", "150")  # consultas lentas para poder cancelar a mitad
    assert client.post(f"/api/projects/{pid}/run", json={"confirmo_coste": True}).status_code == 202
    time.sleep(1.0)
    assert client.post(f"/api/projects/{pid}/run/cancel").status_code == 200
    prog = wait_done(client, pid)
    assert prog["estado"] == "interrumpido"
    assert client.get(f"/api/projects/{pid}").json()["estado"] == "interrumpido"
    monkeypatch.delenv("FAKE_OR_DELAY_MS")
    assert client.post(f"/api/projects/{pid}/run/resume", json={"confirmo_coste": True}).status_code == 202
    assert wait_done(client, pid)["estado"] == "completado"


def test_sin_catalogo_no_se_pueden_validar_los_modelos_pero_no_se_bloquea(client, fake_openrouter, monkeypatch):
    import geo.openrouter as orc

    pid = _preparar(client)

    def sin_catalogo(*_a, **_k):
        raise requests.ConnectionError("sin red")

    monkeypatch.setattr(orc, "list_models", sin_catalogo)
    monkeypatch.setitem(orc._models_cache, "data", None)
    assert client.get("/api/settings").json()["modelos_inexistentes"] is None  # la interfaz avisa de que no se validaron
    assert client.post(f"/api/projects/{pid}/run", json={"confirmo_coste": True}).status_code == 202
    assert wait_done(client, pid)["estado"] == "esperando_revision"


# ------------------------------------------------------------------ precio de la búsqueda web


def test_la_estimacion_usa_el_precio_de_busqueda_del_catalogo(fake_openrouter):
    import geo.openrouter as orc

    assert orc.web_search_price("perplexity/sonar") is None  # sin catálogo descargado no se sale a la red
    orc.list_models(force=True)
    assert orc.web_search_price("perplexity/sonar") == 0.005
    assert orc.web_search_price("google/gemini-2.5-flash") == 0.014
    assert orc.web_search_price("fake/model") is None  # el catálogo no lo declara: se usa el orientativo
    assert orc.web_search_price("no/existe") is None
