"""Motor conversacional del estudio en vivo vía OpenRouter (ChatGPT, Gemini, Claude y Perplexity) con búsqueda web."""

from __future__ import annotations

import hashlib
import json
import re
import zlib
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Sequence

import requests

from geo import openrouter as _openrouter
from geo import search_config as _search
from geo import settings as _settings
from geo.config import CACHE_DIR
from geo.engines.openai_engine import extract_domain

ENGINE_SETTING_KEYS: dict[str, str] = {
    "ChatGPT": "ENGINE_MODEL_CHATGPT",
    "Gemini": "ENGINE_MODEL_GEMINI",
    "Claude": "ENGINE_MODEL_CLAUDE",
    "Perplexity": "ENGINE_MODEL_PERPLEXITY",
}
DEFAULT_ENGINE_MODELS: dict[str, str] = {
    "ChatGPT": "openai/gpt-4o-mini",
    "Gemini": "google/gemini-2.5-flash",
    "Claude": "anthropic/claude-haiku-4.5",
    "Perplexity": "perplexity/sonar",
}
ENGINE_TEMPERATURE = 0.7
ENGINE_MAX_TOKENS = 3000  # por defecto; `ENGINE_MAX_TOKENS` y `ENGINE_MAX_TOKENS_<MOTOR>` en Ajustes lo cambian

_URL_RE = re.compile(r"https?://[^\s)\]>\"']+")


@dataclass
class EngineResult:
    """Resultado de una consulta a un motor."""

    motor: str
    model: str
    texto: str
    urls: list[str] = field(default_factory=list)
    dominios: list[str] = field(default_factory=list)
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float | None = None
    cached: bool = False
    simulado: bool = False
    finish_reason: str | None = None
    truncada: bool = False           # cortada por el tope de tokens (`finish_reason == "length"`): no se cachea
    busqueda: str = ""               # configuración de búsqueda con la que se obtuvo (p. ej. «parallel:fast:3»)
    max_tokens: int = 0
    usage: dict = field(default_factory=dict)  # desglose de coste que informa OpenRouter


def engine_model(motor: str) -> str:
    """Modelo de OpenRouter configurado para el motor (Ajustes → ENGINE_MODEL_*)."""
    if motor not in ENGINE_SETTING_KEYS:
        raise ValueError(f"Motor no soportado: {motor}")
    return _settings.get(ENGINE_SETTING_KEYS[motor]).strip() or DEFAULT_ENGINE_MODELS[motor]


def engine_search(motor: str) -> _search.Busqueda:
    """Configuración de búsqueda web del motor (Ajustes → ENGINE_SEARCH_*)."""
    return _search.parse(_settings.get(f"ENGINE_SEARCH_{motor.upper()}"))


def engine_max_tokens(motor: str) -> int:
    """Tope de tokens de salida del motor: `ENGINE_MAX_TOKENS_<MOTOR>`, si no `ENGINE_MAX_TOKENS`, si no el valor por defecto."""
    for clave in (f"ENGINE_MAX_TOKENS_{motor.upper()}", "ENGINE_MAX_TOKENS"):
        try:
            valor = int(_settings.get(clave).strip() or 0)
        except ValueError:
            valor = 0
        if valor > 0:
            return valor
    return ENGINE_MAX_TOKENS


def _cache_file(motor: str, model: str, repeticion: int, prompt: str, cache_dir: Path | None, *, max_tokens: int = 0, busqueda: str = "") -> Path:
    """Una entrada por (motor, modelo, repetición, tope de tokens, búsqueda, prompt): cambiar cualquier parte de la configuración
    no reutiliza respuestas obtenidas con otra, y dos motores con el mismo modelo no comparten respuesta."""
    base = Path(cache_dir) if cache_dir is not None else CACHE_DIR / "engines"
    base.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(f"openrouter|{motor}|{model}|{repeticion}|{max_tokens}|{busqueda}|{prompt}".encode("utf-8")).hexdigest()[:32]
    return base / f"or_{digest}.json"


_REDIRECCIONES = ("vertexaisearch.cloud.google.com", "grounding-api-redirect")
_DOMINIO = re.compile(r"^(?:www\.)?([a-z0-9][a-z0-9-]*(?:\.[a-z0-9-]+)+)$")
_destinos: dict[str, str | None] = {}


def es_redireccion(url: str) -> bool:
    """Enlace de redirección del grounding de Gemini (no dice nada de la web de origen)."""
    return any(h in url for h in _REDIRECCIONES)


def _destino_por_head(url: str) -> str | None:
    """Sigue la redirección con una petición HEAD (sin coste de API). `None` si falla o sigue siendo una redirección."""
    if url not in _destinos:
        try:
            final = requests.head(url, allow_redirects=True, timeout=6).url
            _destinos[url] = None if es_redireccion(final) else final
        except Exception:  # noqa: BLE001 - red caída, 4xx, etc.: el enlace simplemente no se cuenta
            _destinos[url] = None
    return _destinos[url]


def resolver_redirecciones(urls: Sequence[str], titulos: dict[str, str] | None = None) -> list[str]:
    """Sustituye los enlaces de redirección de Gemini por la web real: primero por el título de la cita (si es un dominio) y,
    si no, siguiendo la redirección. Los que no se pueden resolver se descartan: no cuentan como dominio."""
    out: list[str] = []
    for u in urls:
        nueva: str | None = u
        if es_redireccion(u):
            m = _DOMINIO.match(((titulos or {}).get(u) or "").strip().lower())
            nueva = f"https://{m.group(1)}/" if m else _destino_por_head(u)
        if nueva and nueva not in out:
            out.append(nueva)
    return out


def _domains_from(urls: Sequence[str]) -> list[str]:
    out: list[str] = []
    for u in urls:
        d = extract_domain(u)
        if d and d not in out:
            out.append(d)
    return out


def mock_run(motor: str, prompt: str, repeticion: int, marcas: Sequence[str] | None = None) -> EngineResult:
    """Respuesta simulada determinista (proveedor mock): sin red ni claves."""
    seed = zlib.crc32(f"{motor}|{repeticion}|{prompt}".encode("utf-8"))
    nombres = list(marcas or [])
    if nombres:
        k = (seed % len(nombres))
        orden = nombres[k:] + nombres[:k]
    else:
        orden = []
    if orden:
        lista = "; ".join(f"{i + 1}. {n}" for i, n in enumerate(orden[:5]))
        texto = f"[Respuesta simulada de {motor}, repetición {repeticion}] Opciones a considerar: {lista}."
    else:
        texto = f"[Respuesta simulada de {motor}, repetición {repeticion}] No hay datos suficientes."
    urls = [f"https://fuente-simulada-{(seed % 5) + 1}.example/articulo"]
    return EngineResult(
        motor=motor,
        model="mock",
        texto=texto,
        urls=urls,
        dominios=_domains_from(urls),
        tokens_in=max(1, len(prompt) // 4),
        tokens_out=max(1, len(texto) // 4),
        cost_usd=0.0,
        simulado=True,
    )


def run(
    motor: str,
    prompt: str,
    repeticion: int = 1,
    *,
    model: str | None = None,
    use_cache: bool = True,
    cache_dir: Path | None = None,
    retries: int = 2,
    api_key: str | None = None,
) -> EngineResult:
    """Consulta `prompt` al motor con búsqueda web activa y devuelve texto, URLs citadas, dominios y coste.

    Caché en disco por (modelo, repetición, prompt). Los fallos no se cachean y se propagan como
    `geo.openrouter.OpenRouterError` (el llamador decide si reintenta o excluye la llamada).
    """
    chosen = model or engine_model(motor)
    busqueda, tope = engine_search(motor), engine_max_tokens(motor)
    cpath = _cache_file(motor, chosen, repeticion, prompt, cache_dir, max_tokens=tope, busqueda=str(busqueda))
    if use_cache and cpath.exists():
        try:
            data = json.loads(cpath.read_text(encoding="utf-8"))
            res = EngineResult(**data)
            res.cached = True
            return res
        except Exception:
            pass

    res_chat = _openrouter.chat(
        [{"role": "user", "content": prompt}],
        model=chosen,
        temperature=ENGINE_TEMPERATURE,
        json_mode=False,
        web_search=busqueda.activa,
        web_config=busqueda,
        max_tokens=tope,
        api_key=api_key,
        retries=retries,
    )
    if not (res_chat.text or "").strip():
        # p. ej. Gemini con un motor de búsqueda externo: termina con `tool_calls` y sin texto. No es una respuesta: no se cachea,
        # se reintenta una vez y, si sigue vacía, cuenta como fallo de la consulta (el estudio no la rellena en silencio).
        raise _openrouter.OpenRouterError(
            f"Respuesta vacía de {chosen} (finish_reason={res_chat.finish_reason}, búsqueda {busqueda}).", status=200, retryable=True
        )
    urls = list(res_chat.citations)
    for u in _URL_RE.findall(res_chat.text or ""):
        u = u.rstrip(".,;")
        if u not in urls:
            urls.append(u)
    urls = resolver_redirecciones(urls, res_chat.citation_titles)
    truncada = res_chat.finish_reason == "length"
    result = EngineResult(
        motor=motor,
        model=res_chat.model or chosen,
        texto=res_chat.text,
        urls=urls,
        dominios=_domains_from(urls),
        tokens_in=res_chat.tokens_in,
        tokens_out=res_chat.tokens_out,
        cost_usd=res_chat.cost_usd,
        finish_reason=res_chat.finish_reason,
        truncada=truncada,
        busqueda=str(busqueda),
        max_tokens=tope,
        usage=res_chat.usage,
    )
    if use_cache and not truncada:  # una respuesta cortada por longitud no es válida: no se reutiliza
        payload = asdict(result)
        payload["cached"] = False
        cpath.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return result
