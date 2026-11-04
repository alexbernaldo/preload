"""Router `settings`."""

from __future__ import annotations

from typing import Any
from fastapi import APIRouter

from backend.api_models import Limits, ModelPrices, ModelRoles, Settings, SettingsTest, SettingsUpdate
from backend.deps import get_data_dir
from backend.services import models_check
from geo import openrouter as orc
from geo import settings as gs

router = APIRouter()


def _get_settings_payload() -> Settings:
    cur = gs.current()
    raw_key = cur.get("OPENROUTER_API_KEY", "")
    has_key = bool(raw_key.strip())
    presentacion = gs.get("PRESENTATION_MODE").strip().lower() in ("1", "true", "si", "sí", "on")
    # En modo presentación ni la máscara de la clave ni la ruta de la carpeta de datos (con el usuario del sistema) salen del servidor.
    masked = gs.mask(raw_key) if has_key and not presentacion else None
    
    roles = ModelRoles(
        juez=cur.get("LLM_MODEL"),
        redaccion=cur.get("LLM_MODEL_WRITER"),
        propuesta=cur.get("LLM_MODEL_PROPOSER"),
        chatgpt=cur.get("ENGINE_MODEL_CHATGPT"),
        gemini=cur.get("ENGINE_MODEL_GEMINI"),
        claude=cur.get("ENGINE_MODEL_CLAUDE"),
        perplexity=cur.get("ENGINE_MODEL_PERPLEXITY"),
    )
    
    limits = Limits(
        concurrencia=gs.get_int("LLM_CONCURRENCY"),
        max_llamadas=gs.get_int("MAX_LLM_CALLS"),
        tope_gasto_eur=gs.get_float("MAX_BUDGET_EUR"),
        usd_eur=gs.get_float("USD_EUR"),
    )
    
    data_dir = str(get_data_dir())
    
    return Settings(
        clave_configurada=has_key,
        clave_mascara=masked,
        modelos=roles,
        limites=limits,
        carpeta_datos=None if presentacion else data_dir,
        modo_presentacion=presentacion,
        busqueda={k: gs.get(f"ENGINE_SEARCH_{k.upper()}") for k in ("chatgpt", "gemini", "claude", "perplexity")},
        agencia=gs.get("AGENCY_NAME"),
        consultor=gs.get("CONSULTANT_NAME"),
        modelos_inexistentes=(models_check.missing_models() if gs.get("LLM_PROVIDER").strip().lower() == "openrouter" else []),
    )


@router.get("/settings", response_model=Settings, summary="Ajustes (la clave nunca se devuelve)")
def get_settings() -> Settings:
    return _get_settings_payload()


@router.put("/settings", response_model=Settings, summary="Guarda ajustes")
def put_settings(body: SettingsUpdate) -> Settings:
    to_save: dict[str, str] = {}
    if body.clave is not None:
        to_save["OPENROUTER_API_KEY"] = body.clave
    if body.modelos:
        m = body.modelos
        if m.juez:
            to_save["LLM_MODEL"] = m.juez
        if m.redaccion:
            to_save["LLM_MODEL_WRITER"] = m.redaccion
        if m.propuesta:
            to_save["LLM_MODEL_PROPOSER"] = m.propuesta
        if m.chatgpt:
            to_save["ENGINE_MODEL_CHATGPT"] = m.chatgpt
        if m.gemini:
            to_save["ENGINE_MODEL_GEMINI"] = m.gemini
        if m.claude:
            to_save["ENGINE_MODEL_CLAUDE"] = m.claude
        if m.perplexity:
            to_save["ENGINE_MODEL_PERPLEXITY"] = m.perplexity
    if body.busqueda:
        from geo import search_config

        for motor, spec in body.busqueda.items():
            if motor.lower() in ("chatgpt", "gemini", "claude", "perplexity") and spec.strip():
                to_save[f"ENGINE_SEARCH_{motor.upper()}"] = str(search_config.parse(spec))  # forma canónica
    if body.agencia is not None:
        to_save["AGENCY_NAME"] = body.agencia.strip()
    if body.consultor is not None:
        to_save["CONSULTANT_NAME"] = body.consultor.strip()
    if body.modo_presentacion is not None:
        to_save["PRESENTATION_MODE"] = "1" if body.modo_presentacion else "0"
    if body.limites:
        lim = body.limites
        to_save["LLM_CONCURRENCY"] = str(lim.concurrencia)
        to_save["MAX_LLM_CALLS"] = str(lim.max_llamadas)
        to_save["MAX_BUDGET_EUR"] = str(lim.tope_gasto_eur)
        to_save["USD_EUR"] = str(lim.usd_eur)
    
    if to_save:
        gs.save(to_save)
    return _get_settings_payload()


@router.post("/settings/test", response_model=SettingsTest, summary="Prueba la conexión con OpenRouter")
def post_settings_test() -> SettingsTest:
    model = gs.get("LLM_MODEL") or "google/gemini-2.5-flash"
    try:
        res = orc.test_connection(model)
        info = res.get("key") or {}
        coste_usd = res.get("cost_usd")
        return SettingsTest(
            ok=True,
            latencia_ms=int(round(float(res.get("latency_s") or 0.0) * 1000)),
            coste_eur=round(float(coste_usd) * gs.get_float("USD_EUR"), 5) if coste_usd else 0.0,
            gasto_clave_usd=None if gs.get("PRESENTATION_MODE").strip() == "1" else info.get("usage"),
            limite_clave_usd=None if gs.get("PRESENTATION_MODE").strip() == "1" else info.get("limit"),
            mensaje=f"Conexión con OpenRouter correcta (modelo {res.get('model') or model}).",
        )
    except Exception as exc:
        return SettingsTest(
            ok=False,
            mensaje=f"Error al conectar con OpenRouter: {exc}",
        )


@router.get("/settings/models", response_model=list[ModelPrices], summary="Catálogo de OpenRouter (caché 1 h)")
def get_settings_models() -> list[ModelPrices]:
    try:
        raw_models = orc.list_models()
    except Exception:
        raw_models = orc.cached_models() or []
    
    out: list[ModelPrices] = []
    for m in raw_models:
        out.append(
            ModelPrices(
                id=m["id"],
                nombre=m.get("name"),
                precio_in_usd_m=m.get("price_in_per_m"),
                precio_out_usd_m=m.get("price_out_per_m"),
                contexto=m.get("context"),
            )
        )
    return out
