"""Modo compartido (HOSTED=1): acceso con código, sesión, reglas del invitado, ejemplos en solo lectura, clave propia y tope de gasto."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Iterator

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

import backend.deps as deps
from backend.main import app
from backend.services import compartido
from geo import openrouter as orc
from geo import settings as gs

CODIGO = "codigo-de-prueba-77"
EJEMPLO = "Ejemplo compartido de prueba"


@pytest.fixture(autouse=True)
def modo_compartido(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("HOSTED", "1")
    monkeypatch.setenv("ACCESS_CODE_HASH", compartido.generar_hash(CODIGO))
    monkeypatch.setenv("SHARED_BUDGET_EUR", "1.0")
    monkeypatch.setenv("SHARED_EXAMPLES", EJEMPLO)
    monkeypatch.setenv("GEO_EJEMPLO", "0")
    compartido.reiniciar_estado()
    compartido.instalar()
    yield
    monkeypatch.undo()
    compartido.reiniciar_estado()
    compartido.instalar()


def entrar(client: TestClient, codigo: str = CODIGO):
    return client.post("/api/acceso/entrar", json={"codigo": codigo})


def invitado() -> TestClient:
    c = TestClient(app)
    assert entrar(c).status_code == 200
    return c


@pytest.fixture
def anfitrion_crea():
    def _crear(nombre: str, tipo: str = "prospecto") -> str:
        return deps.get_store().create(nombre, tipo)["id"]

    return _crear


# ---------------------------------------------------------------- acceso
def test_solo_health_y_acceso_sin_sesion(client: TestClient) -> None:
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/acceso/estado").json()["autenticado"] is False
    for ruta in ("/api/projects", "/api/settings", "/api/estimates/total?project_id=x"):
        r = client.get(ruta)
        assert r.status_code == 401 and r.json()["error"]["code"] == "no_autenticado"
    assert client.get("/api/docs").status_code == 404 and client.get("/api/openapi.json").status_code == 404


def test_codigo_incorrecto_y_correcto(client: TestClient) -> None:
    r = entrar(client, "no-es")
    assert r.status_code == 401 and r.json()["error"]["code"] == "codigo_incorrecto"
    assert client.get("/api/projects").status_code == 401
    assert entrar(client).status_code == 200
    assert client.get("/api/projects").status_code == 200
    assert client.get("/api/acceso/estado").json()["autenticado"] is True


def test_cookie_segura_y_con_caducidad(client: TestClient) -> None:
    r = client.post("/api/acceso/entrar", json={"codigo": CODIGO}, headers={"x-forwarded-proto": "https"})
    cab = r.headers["set-cookie"].lower()
    assert "httponly" in cab and "samesite=lax" in cab and "secure" in cab and f"max-age={48 * 3600}" in cab


def test_limite_de_intentos_fallidos(client: TestClient) -> None:
    for _ in range(compartido.INTENTOS_MAX):
        assert entrar(client, "mal").status_code == 401
    r = entrar(client)  # ni siquiera el código bueno entra mientras dura el bloqueo
    assert r.status_code == 429 and r.json()["error"]["code"] == "demasiados_intentos"
    assert r.json()["error"]["detail"]["reintentar_en_s"] > 0


def test_sesion_caducada_o_manipulada_no_vale(client: TestClient) -> None:
    sid = "abc123"
    exp = int(time.time()) - 10
    client.cookies.set(compartido.COOKIE, f"{sid}.{exp}.{compartido._firma(f'{sid}.{exp}')}")
    assert client.get("/api/projects").status_code == 401
    token, _ = compartido.crear_sesion()
    client.cookies.set(compartido.COOKIE, token[:-3] + "000")
    assert client.get("/api/projects").status_code == 401


def test_cambiar_el_codigo_cierra_las_sesiones(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    assert entrar(client).status_code == 200
    monkeypatch.setenv("ACCESS_CODE_HASH", compartido.generar_hash("otro-codigo-distinto"))
    assert client.get("/api/projects").status_code == 401


def test_hash_del_codigo() -> None:
    codigo = "mi-codigo-sin-hex-zz"  # con letras fuera de a–f: el hash es hexadecimal y no puede contenerlo por azar
    h = compartido.generar_hash(codigo)
    assert h.startswith("pbkdf2_sha256:") and codigo not in h
    assert compartido.verificar_codigo(codigo, h) and not compartido.verificar_codigo(codigo + "x", h)
    assert compartido.generar_hash(codigo) != h  # sal distinta cada vez
    assert not compartido.verificar_codigo(codigo, "") and not compartido.verificar_codigo(codigo, "basura")


def test_sin_codigo_configurado_nadie_entra(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ACCESS_CODE_HASH", "")
    assert entrar(client).status_code == 503
    assert client.get("/api/projects").status_code == 401


# ---------------------------------------------------------------- reglas del invitado
def test_ajustes_de_solo_lectura_y_presentacion_forzada() -> None:
    c = invitado()
    s = c.get("/api/settings")
    assert s.status_code == 200 and s.json()["modo_presentacion"] is True and s.json()["clave_mascara"] is None
    assert c.put("/api/settings", json={"modo_presentacion": False}).json()["error"]["code"] == "solo_lectura"
    assert c.put("/api/settings", json={"clave": "sk-or-lo-que-sea-12345678"}).status_code == 403
    assert c.post("/api/settings/test").status_code == 403


def test_sin_calidad_y_trazas() -> None:
    c = invitado()
    pid = c.post("/api/projects", json={"nombre": "Mío", "tipo": "prospecto"}).json()["id"]
    assert c.get(f"/api/projects/{pid}/quality").status_code == 403
    assert c.get(f"/api/projects/{pid}/traces").status_code == 403


def test_ejemplo_visible_y_de_solo_lectura(anfitrion_crea) -> None:
    ejemplo = anfitrion_crea(EJEMPLO)
    c = invitado()
    assert ejemplo in [p["id"] for p in c.get("/api/projects").json()]
    assert c.get(f"/api/projects/{ejemplo}").status_code == 200
    for metodo, ruta, cuerpo in (("post", "/proposal/regenerate", {"confirmo_coste": True}), ("patch", "", {"nombre": "x"}),
                                  ("put", "/ficha", {}), ("post", "/market/discovered/add", {}), ("post", "/duplicate", None)):
        r = getattr(c, metodo)(f"/api/projects/{ejemplo}{ruta}", **({"json": cuerpo} if cuerpo is not None else {}))
        assert r.status_code == 403 and r.json()["error"]["code"] == "ejemplo_solo_lectura", (metodo, ruta)
    assert c.delete(f"/api/projects/{ejemplo}?confirm={EJEMPLO}").status_code == 403
    r = c.post(f"/api/projects/{ejemplo}/plan/simulate", json={})  # solo calcula: la regla no lo bloquea
    assert r.json().get("error", {}).get("code") != "ejemplo_solo_lectura"


def test_cada_invitado_ve_solo_lo_suyo(anfitrion_crea) -> None:
    ajeno = anfitrion_crea("Proyecto del anfitrión")
    a, b = invitado(), invitado()
    pa = a.post("/api/projects", json={"nombre": "De A", "tipo": "prospecto"}).json()["id"]
    assert [p["id"] for p in a.get("/api/projects").json()] == [pa]
    assert b.get("/api/projects").json() == []
    assert b.get(f"/api/projects/{pa}").status_code == 404
    assert a.get(f"/api/projects/{ajeno}").status_code == 404
    assert a.patch(f"/api/projects/{pa}", json={"nombre": "Renombrado"}).status_code == 200
    assert a.post(f"/api/projects/{pa}/duplicate").status_code == 201
    assert len(a.get("/api/projects").json()) == 2
    assert a.get(f"/api/estimates/total?project_id={ajeno}").status_code == 404
    assert a.delete(f"/api/projects/{pa}?confirm=Renombrado").status_code == 204


# ---------------------------------------------------------------- clave propia y gasto
@app.get("/api/_sonda_clave", include_in_schema=False)
def _sonda() -> dict[str, str | None]:
    return {"clave": gs.clave_sesion()}


app.router.routes.insert(0, app.router.routes.pop())  # antes de la ruta comodín que sirve la web


def test_clave_propia_solo_en_memoria_y_solo_para_su_sesion() -> None:
    a, b = invitado(), invitado()
    clave = "sk-or-v1-clave-del-invitado-A-0123456789"
    assert a.put("/api/acceso/clave", json={"clave": clave}).json() == {"clave_propia": True}
    assert a.get("/api/_sonda_clave").json()["clave"] == clave
    assert b.get("/api/_sonda_clave").json()["clave"] is None
    assert a.get("/api/acceso/estado").json()["clave_propia"] is True and b.get("/api/acceso/estado").json()["clave_propia"] is False
    texto = gs.ENV_PATH.read_text(encoding="utf-8") if gs.ENV_PATH.exists() else ""
    assert clave not in texto
    assert clave not in repr(a.get("/api/settings").json())
    assert a.put("/api/acceso/clave", json={"clave": "corta"}).status_code == 422
    assert a.delete("/api/acceso/clave").json() == {"clave_propia": False}
    assert a.get("/api/_sonda_clave").json()["clave"] is None


class _Resp:
    status_code = 200

    def json(self) -> dict:
        return {"choices": [{"message": {"content": "{}"}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 1, "completion_tokens": 1, "cost": 0.25}}


def _llamadas(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    cabeceras: list[str] = []

    def falso(url, json=None, headers=None, timeout=0):
        cabeceras.append(headers["Authorization"])
        return _Resp()

    monkeypatch.setattr(orc.requests, "post", falso)
    monkeypatch.setenv("OPENROUTER_API_KEY", "clave-del-anfitrion")
    monkeypatch.setenv("USD_EUR", "1.0")
    return cabeceras


def test_gasto_con_la_clave_del_anfitrion_se_apunta_y_tiene_tope(monkeypatch: pytest.MonkeyPatch) -> None:
    llamadas = _llamadas(monkeypatch)
    for _ in range(4):
        orc.chat([{"role": "user", "content": "hola"}], model="m")
    assert compartido.gastado_eur() == pytest.approx(1.0)
    assert (compartido.carpeta() / "gasto.json").exists()  # persistido en disco
    n = len(llamadas)
    with pytest.raises(orc.OpenRouterError) as e:
        orc.chat([{"role": "user", "content": "hola"}], model="m")
    assert "límite de gasto del modo compartido" in str(e.value) and len(llamadas) == n  # ni se llega a llamar
    assert compartido.estado_presupuesto()["agotado"] is True


def test_con_clave_propia_no_se_gasta_el_tope(monkeypatch: pytest.MonkeyPatch) -> None:
    llamadas = _llamadas(monkeypatch)
    token = gs.fijar_clave_sesion("sk-or-clave-propia-0123456789")
    try:
        for _ in range(6):  # más que el tope: con la clave propia no cuenta ni se bloquea
            orc.chat([{"role": "user", "content": "hola"}], model="m")
    finally:
        gs._CLAVE_SESION.reset(token)
    assert compartido.gastado_eur() == 0.0
    assert all(h == "Bearer sk-or-clave-propia-0123456789" for h in llamadas)


def test_lanzar_con_estimacion_mayor_que_lo_que_queda() -> None:
    compartido.comprobar_lanzamiento(0.5)  # cabe
    compartido.registrar_gasto(0.8)
    with pytest.raises(HTTPException) as e:
        compartido.comprobar_lanzamiento(0.5)
    assert e.value.detail["code"] == "presupuesto_compartido" and "0,20 €" in e.value.detail["message"]
    token = gs.fijar_clave_sesion("sk-or-clave-propia-0123456789")
    try:
        compartido.comprobar_lanzamiento(5.0)  # con su clave no hay tope compartido
    finally:
        gs._CLAVE_SESION.reset(token)


def test_sin_hosted_todo_sigue_igual(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HOSTED", "0")
    compartido.instalar()
    assert client.get("/api/acceso/estado").json() == {"hosted": False, "autenticado": True}
    assert client.get("/api/projects").status_code == 200
    assert orc.GUARDIA_GASTO is None and orc.REGISTRO_GASTO is None


def test_el_bloqueo_es_por_origen_y_el_estado_anonimo_no_filtra_nada(client: TestClient) -> None:
    pesado = {"cf-connecting-ip": "203.0.113.50"}
    for _ in range(compartido.INTENTOS_MAX):
        assert client.post("/api/acceso/entrar", json={"codigo": "mal"}, headers=pesado).status_code == 401
    assert client.post("/api/acceso/entrar", json={"codigo": CODIGO}, headers=pesado).status_code == 429
    otro = {"cf-connecting-ip": "198.51.100.8"}  # otro origen no queda bloqueado
    assert client.post("/api/acceso/entrar", json={"codigo": CODIGO}, headers=otro).status_code == 200
    anonimo = TestClient(app).get("/api/acceso/estado").json()
    assert set(anonimo) == {"hosted", "autenticado", "configurado", "aviso_privacidad"}  # sin presupuesto ni ejemplos


def test_salir_cierra_la_sesion_y_borra_la_clave_propia() -> None:
    c = invitado()
    c.put("/api/acceso/clave", json={"clave": "sk-or-v1-clave-del-invitado-0123456789"})
    assert c.post("/api/acceso/salir").json() == {"ok": True}
    assert c.get("/api/projects").status_code == 401
    assert compartido._claves == {}
