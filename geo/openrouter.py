"""Cliente HTTP mínimo para OpenRouter (API compatible con OpenAI)."""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from typing import Any

import requests

from collections.abc import Callable

from geo.settings import clave_sesion, get, get_float

try:  # usa el almacén de certificados del sistema (redes con inspección TLS); sin el paquete se usa el de certifi
    import truststore

    truststore.inject_into_ssl()
except Exception:  # noqa: BLE001 - es opcional
    pass

DEFAULT_BASE_URL = "https://openrouter.ai/api/v1"
APP_TITLE = "Preload"

NON_RETRYABLE = {400, 401, 402, 403, 404}
RETRYABLE = {408, 429, 500, 502, 503, 504}


class OpenRouterError(RuntimeError):
    def __init__(self, message: str, status: int | None = None, retryable: bool = False):
        super().__init__(message)
        self.status = status
        self.retryable = retryable


@dataclass
class ChatResult:
    text: str
    model: str
    tokens_in: int
    tokens_out: int
    cost_usd: float | None
    citations: list[str] = field(default_factory=list)
    raw: dict = field(default_factory=dict)
    finish_reason: str | None = None  # `length` = respuesta cortada por el tope de tokens
    usage: dict = field(default_factory=dict)  # `usage` tal cual lo devuelve OpenRouter (coste y desglose)
    citation_titles: dict[str, str] = field(default_factory=dict)  # url -> título de la cita


def _base_url() -> str:
    return (os.getenv("OPENROUTER_BASE_URL") or get("OPENROUTER_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")


# Ganchos del modo compartido (los pone backend/services/compartido.py): comprueban el tope antes de cada llamada con la clave
# del anfitrión y apuntan su coste después. Con la clave propia del invitado no se llaman.
GUARDIA_GASTO: Callable[[], None] | None = None
REGISTRO_GASTO: Callable[[float], None] | None = None


def _api_key(api_key: str | None) -> str:
    if api_key is not None:
        return api_key.strip()
    propia = clave_sesion()
    if propia:
        return propia
    env = os.getenv("OPENROUTER_API_KEY")
    if env is not None and env.strip() != "":
        return env.strip()
    return get("OPENROUTER_API_KEY").strip()


def _search_payload(cfg) -> dict:
    from geo.search_config import payload

    return payload(cfg)


def _headers(api_key: str) -> dict[str, str]:
    h = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    referer = os.getenv("OPENROUTER_HTTP_REFERER", "https://geo-copilot.local")
    h["HTTP-Referer"] = referer
    h["X-Title"] = APP_TITLE
    return h


MAX_RETRY_AFTER_S = 60.0

NO_CREDIT_HINT = (
    "Sin saldo en OpenRouter (HTTP 402): añade crédito en openrouter.ai/settings/credits "
    "y reanuda el trabajo; lo ya pagado queda en la caché y no se repite"
)


def _wait_seconds(resp: requests.Response | None, attempt: int) -> float:
    """Espera antes de reintentar: la cabecera `Retry-After` del proveedor (segundos o fecha HTTP) o la espera exponencial."""
    default = float(min(2 ** attempt, 10))
    if resp is None:
        return default
    raw = (resp.headers.get("Retry-After") or "").strip()
    if not raw:
        return default
    try:
        return max(0.0, min(float(raw), MAX_RETRY_AFTER_S))
    except ValueError:
        pass
    try:
        from email.utils import parsedate_to_datetime
        from datetime import datetime, timezone

        when = parsedate_to_datetime(raw)
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        return max(0.0, min((when - datetime.now(timezone.utc)).total_seconds(), MAX_RETRY_AFTER_S))
    except Exception:
        return default


def _citation_titles(data: dict) -> dict[str, str]:
    """Título de cada cita (`url_citation.title`), por URL: en Gemini es lo único que dice de qué dominio viene un enlace de redirección."""
    try:
        msg = data["choices"][0]["message"]
    except Exception:
        return {}
    out: dict[str, str] = {}
    for a in msg.get("annotations") or []:
        if isinstance(a, dict) and a.get("type") == "url_citation":
            uc = a.get("url_citation") or {}
            if uc.get("url") and uc.get("title"):
                out[uc["url"]] = str(uc["title"])
    return out


def _extract_citations(data: dict) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    try:
        msg = data["choices"][0]["message"]
    except Exception:
        msg = {}
    annotations = msg.get("annotations") or []
    for a in annotations:
        if isinstance(a, dict) and a.get("type") == "url_citation":
            url = (a.get("url_citation") or {}).get("url")
            if url and url not in seen:
                seen.add(url)
                out.append(url)
    # perplexity style
    for c in data.get("citations") or []:
        if isinstance(c, str) and c not in seen:
            seen.add(c)
            out.append(c)
        elif isinstance(c, dict):
            url = c.get("url")
            if url and url not in seen:
                seen.add(url)
                out.append(url)
    return out


def chat(messages, *, model, temperature=0.0, json_mode=False, web_search=False,
         max_tokens=4096, api_key=None, retries=4, web_config=None) -> ChatResult:
    """`web_search`: activa la búsqueda web. `web_config` (`geo.search_config.Busqueda`) la configura; sin ella, el plugin web por defecto."""
    key = _api_key(api_key)
    if not key:
        raise OpenRouterError("Falta OPENROUTER_API_KEY.", status=401, retryable=False)

    con_clave_del_anfitrion = api_key is None and not clave_sesion()
    if con_clave_del_anfitrion and GUARDIA_GASTO is not None:
        GUARDIA_GASTO()

    url = f"{_base_url()}/chat/completions"
    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "usage": {"include": True},
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    if web_search and not str(model).startswith("perplexity/"):  # Perplexity (sonar) ya busca por sí mismo
        if web_config is None:
            payload["plugins"] = [{"id": "web", "max_results": 5}]
        else:
            payload.update(_search_payload(web_config))

    had_response_format = json_mode
    attempt = 0
    last_exc: Exception | None = None
    while attempt <= retries:
        try:
            resp = requests.post(url, json=payload, headers=_headers(key), timeout=120)
        except requests.RequestException as exc:
            last_exc = exc
            if attempt >= retries:
                raise OpenRouterError(f"Error de red: {exc}", status=None, retryable=True) from exc
            time.sleep(min(2 ** attempt, 10))
            attempt += 1
            continue

        # HTTP 200 con error en cuerpo
        try:
            data = resp.json()
        except Exception:
            data = {}
        if isinstance(data, dict) and "error" in data and resp.status_code == 200:
            # tratar como recuperable
            if attempt >= retries:
                raise OpenRouterError(str(data.get("error")), status=429, retryable=True)
            time.sleep(min(2 ** attempt, 10))
            attempt += 1
            continue

        if resp.status_code in NON_RETRYABLE:
            # 400 con response_format: reintentar una vez sin
            if resp.status_code == 400 and had_response_format and "response_format" in payload:
                del payload["response_format"]
                had_response_format = False
                # no cuenta como reintento
                continue
            msg = ""
            try:
                msg = (data.get("error") or {}).get("message", "") if isinstance(data, dict) else ""
            except Exception:
                msg = ""
            hint = ""
            if resp.status_code == 401:
                hint = "Clave inválida o revocada"
            elif resp.status_code == 402:
                hint = NO_CREDIT_HINT
            elif resp.status_code == 404:
                hint = "Modelo no encontrado"
            full = f"{hint or 'Error del proveedor'}: {msg}".strip(": ").strip()
            # ensure hint present
            if hint and hint not in full:
                full = f"{hint}: {msg}".strip()
            raise OpenRouterError(full or hint or "Error", status=resp.status_code, retryable=False)

        if resp.status_code not in (200,) and resp.status_code not in RETRYABLE:
            # desconocido -> recuperable por defecto si 5xx-ish
            if resp.status_code >= 500:
                pass
            else:
                msg = ""
                try:
                    msg = (data.get("error") or {}).get("message", "") if isinstance(data, dict) else ""
                except Exception:
                    msg = ""
                raise OpenRouterError(msg or f"HTTP {resp.status_code}", status=resp.status_code, retryable=False)

        if resp.status_code in RETRYABLE:
            if attempt >= retries:
                msg = ""
                try:
                    msg = (data.get("error") or {}).get("message", "") if isinstance(data, dict) else ""
                except Exception:
                    msg = ""
                limite = " (límite de peticiones)" if resp.status_code == 429 else ""
                raise OpenRouterError(f"HTTP {resp.status_code}{limite}: {msg}".strip(": ").strip() or f"HTTP {resp.status_code}",
                                      status=resp.status_code, retryable=True)
            time.sleep(_wait_seconds(resp, attempt))
            attempt += 1
            continue

        # 200 OK
        if not isinstance(data, dict) or "choices" not in data or not data["choices"]:
            if attempt >= retries:
                raise OpenRouterError("Respuesta sin choices", status=resp.status_code, retryable=True)
            time.sleep(min(2 ** attempt, 10))
            attempt += 1
            continue

        choice = data["choices"][0]
        msg_obj = choice.get("message") or {}
        text = msg_obj.get("content") or ""
        usage = data.get("usage") or {}
        tok_in = int(usage.get("prompt_tokens") or 0)
        tok_out = int(usage.get("completion_tokens") or 0)
        cost = usage.get("cost")
        cost_usd = float(cost) if cost is not None else None
        if con_clave_del_anfitrion and REGISTRO_GASTO is not None and cost_usd:
            REGISTRO_GASTO(cost_usd * get_float("USD_EUR"))
        citations = _extract_citations(data)
        model_ret = data.get("model") or model
        return ChatResult(text=text, model=model_ret, tokens_in=tok_in, tokens_out=tok_out, cost_usd=cost_usd, citations=citations, raw=data,
                          finish_reason=choice.get("finish_reason"), usage=usage if isinstance(usage, dict) else {},
                          citation_titles=_citation_titles(data))

    raise OpenRouterError("Error inesperado", status=None, retryable=True)


# ---- list_models, model_price, key_info, test_connection ----

_models_cache: dict[str, Any] = {"ts": 0.0, "data": None}
_models_lock = None
try:
    import threading

    _models_lock = threading.Lock()
except Exception:
    _models_lock = None


def _lock():
    if _models_lock is None:
        import threading

        return threading.Lock()
    return _models_lock


def list_models(force: bool = False) -> list[dict]:
    global _models_cache
    now = time.time()
    with _lock():
        if (not force) and _models_cache["data"] is not None and (now - _models_cache["ts"] < 3600):
            return list(_models_cache["data"])
    url = f"{_base_url()}/models"
    # /models no necesita clave, pero enviamos si hay
    key = _api_key(None)
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    resp = requests.get(url, headers=headers, timeout=60)
    resp.raise_for_status()
    data = resp.json()
    raw_models = data.get("data") or data.get("models") or []
    out: list[dict] = []
    for m in raw_models:
        pricing = m.get("pricing") or {}
        pin = pricing.get("prompt")
        pout = pricing.get("completion")
        try:
            price_in_per_m = float(pin) * 1_000_000 if pin is not None else 0.0
        except (TypeError, ValueError):
            price_in_per_m = 0.0
        try:
            price_out_per_m = float(pout) * 1_000_000 if pout is not None else 0.0
        except (TypeError, ValueError):
            price_out_per_m = 0.0
        try:
            web = pricing.get("web_search")
            web_usd = float(web) if web not in (None, "") else None
        except (TypeError, ValueError):
            web_usd = None
        out.append(
            {
                "id": m.get("id"),
                "web_search_usd": web_usd,
                "name": m.get("name") or m.get("id"),
                "price_in_per_m": price_in_per_m,
                "price_out_per_m": price_out_per_m,
                "context": m.get("context_length") or m.get("context"),
            }
        )
    with _lock():
        _models_cache["ts"] = now
        _models_cache["data"] = out
    return list(out)


def cached_models() -> list[dict] | None:
    """Catálogo ya descargado (sin red). `None` si todavía no se ha pedido."""
    with _lock():
        data = _models_cache["data"]
        return list(data) if data is not None else None


def model_price(model_id: str) -> tuple[float, float] | None:
    """Precio por token (entrada, salida). Sin clave configurada y sin catálogo en caché no se sale a la red."""
    if cached_models() is None and not get("OPENROUTER_API_KEY").strip():
        return None
    try:
        models = list_models()
    except Exception:
        return None
    for m in models:
        if m.get("id") == model_id:
            return (m["price_in_per_m"] / 1_000_000.0, m["price_out_per_m"] / 1_000_000.0)
    return None


def web_search_price(model_id: str) -> float | None:
    """Precio en USD de una búsqueda web del modelo según el catálogo (`pricing.web_search`); `None` si no consta.
    Como `model_price`, no sale a la red: usa el catálogo ya descargado."""
    models = cached_models()
    if models is None:
        return None
    for m in models:
        if m.get("id") == model_id:
            return m.get("web_search_usd")
    return None


def key_info(api_key: str | None = None) -> dict:
    key = _api_key(api_key)
    url = f"{_base_url()}/key"
    resp = requests.get(url, headers=_headers(key), timeout=60)
    if resp.status_code != 200:
        raise OpenRouterError("No se pudo consultar la clave", status=resp.status_code, retryable=False)
    data = resp.json()
    d = data.get("data") or data
    return {
        "label": d.get("label"),
        "usage": d.get("usage"),
        "limit": d.get("limit"),
        "is_free_tier": d.get("is_free_tier", False),
    }


def test_connection(model: str, api_key: str | None = None) -> dict:
    import time as _t

    info = key_info(api_key)
    key = _api_key(api_key)
    t0 = _t.time()
    res = chat(
        [{"role": "user", "content": "Responde solo con {\"ok\": true}"}],
        model=model,
        temperature=0.0,
        json_mode=True,
        api_key=key,
        retries=1,
    )
    latency = _t.time() - t0
    return {
        "key": info,
        "model": res.model,
        "latency_s": round(latency, 3),
        "reply": res.text,
        "cost_usd": res.cost_usd,
    }
