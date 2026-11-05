"""El frontend compilado se sirve con respaldo de SPA: F5 y los enlaces directos funcionan."""

from __future__ import annotations

import pytest

import backend.main as main


@pytest.fixture
def dist(tmp_path, monkeypatch):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<html><body>app</body></html>", encoding="utf-8")
    (tmp_path / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    (tmp_path / "secreto.txt").write_text("no", encoding="utf-8")
    monkeypatch.setattr(main, "FRONTEND_DIST", tmp_path)
    return tmp_path


@pytest.mark.parametrize("ruta", ["/", "/ajustes", "/proyectos/nuevo", "/proyectos/p_1/diagnostico", "/proyectos/p_1/propuesta/"])
def test_las_rutas_de_la_spa_devuelven_index(client, dist, ruta):
    r = client.get(ruta)
    assert r.status_code == 200 and "app" in r.text and r.headers["content-type"].startswith("text/html")


def test_los_ficheros_estaticos_se_sirven_tal_cual(client, dist):
    r = client.get("/assets/app.js")
    assert r.status_code == 200 and "console.log" in r.text


def test_un_fichero_con_extension_que_no_existe_es_un_404(client, dist):
    assert client.get("/assets/falta.js").status_code == 404
    assert client.get("/logo.png").status_code == 404


def test_la_api_no_cae_en_el_respaldo(client, dist):
    assert client.get("/api/health").json()["ok"] is True
    r = client.get("/api/no-existe")
    assert r.status_code == 404 and r.headers["content-type"].startswith("application/json")
    assert client.get("/api/projects/p_inexistente").status_code == 404


def test_no_se_sale_de_la_carpeta_del_frontend(client, dist):
    r = client.get("/..%2Fsecreto.txt")
    assert "no" != r.text and r.status_code in (200, 404)
    assert "<body>app</body>" in r.text or r.status_code == 404


def test_sin_frontend_compilado_responde_404(client, tmp_path, monkeypatch):
    monkeypatch.setattr(main, "FRONTEND_DIST", tmp_path / "no-existe")
    assert client.get("/ajustes").status_code == 404


@pytest.mark.parametrize("ruta", ["/", "/index.html", "/ajustes", "/proyectos/p_1/competencia"])
def test_index_html_se_revalida_siempre(client, dist, ruta):
    assert client.get(ruta).headers["cache-control"] == "no-cache"


def test_los_assets_con_hash_no_llevan_no_cache(client, dist):
    assert client.get("/assets/app.js").headers.get("cache-control") != "no-cache"
