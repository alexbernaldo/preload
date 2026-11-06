"""Configuración de la búsqueda web de cada motor del estudio (plugin web de OpenRouter o búsqueda nativa).

Formato del ajuste `ENGINE_SEARCH_<MOTOR>`: `motor[:modo][:max_resultados]`, o `nativa[:low|medium|high]`, o `ninguna`.

    parallel:fast:3     plugin web con el motor de búsqueda Parallel, modo fast, 3 resultados (una sola búsqueda previa)
    exa:fast:3          ídem con Exa
    nativa              búsqueda nativa del proveedor (el modelo decide cuántas búsquedas hace y las cobra una a una)
    nativa:low          nativa con `web_search_options.search_context_size = low`
    ninguna             sin búsqueda web

Con un motor externo (parallel, exa, perplexity, firecrawl) se hace UNA búsqueda por consulta y sus resultados se inyectan en el
prompt: coste fijo y pequeño, pero el asistente deja de usar su propia búsqueda (lo que cambia qué fuentes ve). La búsqueda
nativa reproduce mejor al asistente real y es la más cara. Precios de la documentación de OpenRouter (2026-11).
"""

from __future__ import annotations

from dataclasses import dataclass

EXTERNOS = ("parallel", "exa", "perplexity", "firecrawl")
CONTEXTOS = ("low", "medium", "high")
# USD por petición de búsqueda (hasta 10 resultados; cada resultado adicional, 0,001 $).
PRECIO_PETICION: dict[tuple[str, str], float] = {
    ("parallel", "turbo"): 0.001, ("parallel", "fast"): 0.001, ("parallel", "basic"): 0.005, ("parallel", "advanced"): 0.005,
    ("exa", "instant"): 0.007, ("exa", "fast"): 0.007, ("exa", "auto"): 0.007, ("exa", "deep-lite"): 0.012,
    ("exa", "deep"): 0.012, ("exa", "deep-reasoning"): 0.015,
}
MODO_POR_DEFECTO = {"parallel": "basic", "exa": "auto"}
BUSQUEDAS_NATIVAS_ESPERADAS = 3  # medido: ChatGPT 3, Gemini 4, Claude 2 por consulta
TOKENS_NATIVA = 28000            # medido: 27.588 y 30.082 tokens de entrada en ChatGPT y Claude
TOKENS_BASE_EXTERNA = 400        # la propia pregunta y el prompt del plugin
TOKENS_POR_RESULTADO = 1000      # orientativo (extractos de unos 2.000-4.000 caracteres); se ajusta con el coste real


@dataclass(frozen=True)
class Busqueda:
    motor: str                  # nativa | parallel | exa | perplexity | firecrawl | ninguna
    modo: str | None = None
    max_resultados: int | None = None
    contexto: str | None = None  # solo nativa: low | medium | high

    @property
    def activa(self) -> bool:
        return self.motor != "ninguna"

    def __str__(self) -> str:  # forma canónica; es la que entra en la clave de caché
        if self.motor in ("nativa", "ninguna"):
            return self.motor + (f":{self.contexto}" if self.contexto else "")
        return ":".join(p for p in (self.motor, self.modo, str(self.max_resultados) if self.max_resultados else None) if p)


PROVEEDORES = {"parallel": "Parallel", "exa": "Exa", "perplexity": "Perplexity", "firecrawl": "Firecrawl"}
CONTEXTO_ES = {"low": "contexto bajo", "medium": "contexto medio", "high": "contexto alto"}
LIMITACION = (
    "Limitación metodológica: en los asistentes marcados como «búsqueda externa» las fuentes proceden de un buscador independiente "
    "cuyos resultados se entregan al modelo, no de la búsqueda propia del asistente. Las fuentes y marcas que ven pueden diferir de las "
    "que verían los usuarios reales en la aplicación de cada asistente."
)


def es_nativa(b: Busqueda) -> bool:
    return b.motor == "nativa"


def describir(spec: str | Busqueda | None) -> str:
    """Texto para la interfaz: qué búsqueda usó el asistente (nativa o externa, con proveedor y nº de resultados)."""
    b = spec if isinstance(spec, Busqueda) else parse(spec)
    if b.motor == "ninguna":
        return "Sin búsqueda web"
    if b.motor == "nativa":
        return "Búsqueda nativa del asistente" + (f" · {CONTEXTO_ES[b.contexto]}" if b.contexto else "")
    partes = [f"Búsqueda externa · {PROVEEDORES.get(b.motor, b.motor)}" + (f" (modo {b.modo})" if b.modo else "")]
    if b.max_resultados:
        partes.append(f"{b.max_resultados} resultado{'s' if b.max_resultados != 1 else ''}")
    return " · ".join(partes)


def parse(spec: str | None) -> Busqueda:
    """Interpreta el ajuste. Un valor vacío o desconocido se trata como búsqueda nativa (el comportamiento por defecto de OpenRouter)."""
    partes = [p.strip().lower() for p in (spec or "").split(":") if p.strip()]
    if not partes:
        return Busqueda("nativa")
    motor = {"native": "nativa", "none": "ninguna", "off": "ninguna", "no": "ninguna"}.get(partes[0], partes[0])
    if motor in ("nativa", "ninguna"):
        ctx = next((p for p in partes[1:] if p in CONTEXTOS), None)
        return Busqueda(motor, contexto=ctx if motor == "nativa" else None)
    if motor not in EXTERNOS:
        return Busqueda("nativa")
    modo, n = None, None
    for p in partes[1:]:
        if p.isdigit():
            n = max(1, int(p))
        elif p:
            modo = p
    return Busqueda(motor, modo=modo, max_resultados=n)


def payload(b: Busqueda) -> dict:
    """Campos de la petición a OpenRouter para esta configuración (vacío si no hay búsqueda)."""
    if not b.activa:
        return {}
    if b.motor == "nativa":
        out: dict = {"plugins": [{"id": "web", "engine": "native"}]}
        if b.contexto:
            out["web_search_options"] = {"search_context_size": b.contexto}
        return out
    plugin: dict = {"id": "web", "engine": b.motor}
    if b.modo:
        plugin["mode"] = b.modo
    plugin["max_results"] = b.max_resultados or 5
    return {"plugins": [plugin]}


def precio_busqueda_usd(b: Busqueda, precio_nativo: float | None) -> float:
    """Coste estimado de la búsqueda de una consulta. `precio_nativo`: `pricing.web_search` del catálogo (USD por búsqueda)."""
    if not b.activa:
        return 0.0
    if b.motor == "nativa":
        return BUSQUEDAS_NATIVAS_ESPERADAS * (precio_nativo if precio_nativo is not None else 0.01)
    n = b.max_resultados or 5
    if b.motor == "perplexity":
        base = 0.005
    elif b.motor == "firecrawl":
        return 0.005 + 0.0125 * n
    else:
        base = PRECIO_PETICION.get((b.motor, b.modo or MODO_POR_DEFECTO[b.motor]), 0.007)
    return base + 0.001 * max(0, n - 10)


def tokens_entrada_estimados(b: Busqueda, base_nativa: int = TOKENS_NATIVA) -> int:
    """Tokens de entrada de una consulta: los resultados de la búsqueda se suman al prompt."""
    if not b.activa:
        return 300
    if b.motor == "nativa":
        return base_nativa
    return TOKENS_BASE_EXTERNA + TOKENS_POR_RESULTADO * (b.max_resultados or 5)
