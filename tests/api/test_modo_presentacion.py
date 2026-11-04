"""Modo presentación: ni la clave (ni su máscara) ni la ruta de datos salen del servidor."""

from __future__ import annotations

import pytest

import geo.settings as gs

CLAVE = "sk-or-v1-0123456789abcdef"


@pytest.fixture(autouse=True)
def aislar_env(tmp_path, monkeypatch):
    """Los ajustes se guardan en un `.env` temporal, nunca en el del repositorio."""
    monkeypatch.setattr(gs, "ENV_PATH", tmp_path / ".env")
    monkeypatch.setenv("OPENROUTER_API_KEY", CLAVE)
    monkeypatch.setenv("PRESENTATION_MODE", "0")


def test_sin_modo_presentacion_se_ve_la_mascara_y_la_ruta(client):
    s = client.get("/api/settings").json()
    assert s["modo_presentacion"] is False and s["clave_configurada"] is True
    assert "…" in s["clave_mascara"] and s["carpeta_datos"]


def test_en_modo_presentacion_la_api_no_devuelve_clave_ni_ruta(client):
    ruta = client.get("/api/settings").json()["carpeta_datos"]
    r = client.put("/api/settings", json={"modo_presentacion": True})
    assert r.status_code == 200
    s = r.json()
    assert s["modo_presentacion"] is True and s["clave_configurada"] is True  # la clave sigue funcionando
    assert s["clave_mascara"] is None and s["carpeta_datos"] is None
    texto = client.get("/api/settings").text
    assert CLAVE[:8] not in texto and CLAVE[-4:] not in texto and ruta not in texto and "Users" not in texto


def test_el_modo_presentacion_se_puede_desactivar(client):
    client.put("/api/settings", json={"modo_presentacion": True})
    s = client.put("/api/settings", json={"modo_presentacion": False}).json()
    assert s["modo_presentacion"] is False and s["clave_mascara"] and s["carpeta_datos"]


def test_la_prueba_de_conexion_no_muestra_el_gasto_de_la_clave_en_modo_presentacion(client, fake_openrouter):
    visible = client.post("/api/settings/test").json()
    assert visible["ok"] and visible["limite_clave_usd"] == 10.0
    client.put("/api/settings", json={"modo_presentacion": True})
    oculto = client.post("/api/settings/test").json()
    assert oculto["ok"] and oculto["gasto_clave_usd"] is None and oculto["limite_clave_usd"] is None
