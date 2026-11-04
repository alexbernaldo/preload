"""Descubrimiento de competidores: marcas que los asistentes recomiendan y no están en marcas.csv.

Extracción determinista sobre las respuestas ya guardadas (sin llamadas al LLM): nombres en negrita, textos de enlace y
dominios citados. Cada candidata cuenta en cuántas ejecuciones distintas aparece y guarda esos ids como evidencia.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any
from urllib.parse import urlparse

import pandas as pd
from pydantic import BaseModel, Field

from geo.schemas import Marca
from geo.text import normalize

MAX_CANDIDATAS = 30
_NEGRITA = re.compile(r"\*\*([^*\n]{2,80}?)\*\*")
_ENLACE = re.compile(r"\[([^\]\n]{2,80})\]\((https?://[^)\s]+)\)")
_DOMINIO = re.compile(r"^(?:www\.)?([a-z0-9][a-z0-9\-]*(?:\.[a-z0-9\-]+)*\.(?:com|es|org|net|io|eu|edu|cat|gal|eus))/?$", re.IGNORECASE)

# Palabras con las que empiezan encabezados y frases que no son nombres de marca.
_INICIOS_NO_MARCA = {
    "si", "por", "para", "primera", "segunda", "tercera", "cuarta", "opcion", "opciones", "mi", "tu", "su", "eso", "esto", "ese", "esa",
    "la", "el", "los", "las", "un", "una", "unos", "unas", "en", "con", "sin", "de", "del", "al", "y", "o", "que", "como", "cuando",
    "donde", "ojo", "nota", "importante", "clave", "resumen", "recomendacion", "consejo", "ventajas", "ventaja", "inconvenientes",
    "inconveniente", "conclusion", "pregunta", "respuesta", "ejemplo", "precio", "precios", "horario", "horarios", "nivel", "niveles",
    "todas", "todos", "ambas", "ambos", "tambien", "ademas", "antes", "despues", "mejor", "peor", "depende", "paso", "pasos",
    "puedes", "debes", "tienes", "busca", "elige", "compara", "revisa", "confirma", "pregunta", "recuerda", "evita", "prefiere",
    "online", "presencial", "gratis", "gratuito", "mas", "menos", "tipo", "tipos", "criterio", "criterios", "que", "cual", "cuales",
}
_PALABRAS_GENERICAS = {
    "academia", "academias", "idiomas", "ingles", "aleman", "frances", "curso", "cursos", "clases", "clase", "examen", "examenes",
    "profesor", "profesores", "alumnos", "centro", "centros", "escuela", "escuelas", "grupo", "grupos", "nivel", "tarde", "manana",
}
_MAX_PALABRAS = 5
_CONECTORES = {"de", "del", "la", "el", "y", "&", "of", "the", "and", "for"}
# Exámenes, niveles y ciudades: se citan en negrita pero no son competidores.
_NO_MARCAS = {
    "ielts", "toefl", "toeic", "aptis", "cambridge", "linguaskill", "trinity", "dele", "delf", "goethe", "languagecert", "ket", "pet", "fce",
    "cae", "cpe", "oxford", "b1", "b2", "c1", "c2", "a1", "a2", "madrid", "barcelona", "valencia", "sevilla", "malaga", "bilbao", "alicante",
    "zaragoza", "murcia", "granada", "toledo", "cantabria", "espana", "europa", "online", "zoom", "google", "whatsapp", "youtube",
    "metodo", "metodologia", "recursos", "precios", "horarios", "atencion", "politica", "oferta", "imagen", "estabilidad", "continuidad",
    "flexibilidad", "prueba", "carga", "clases", "cadenas", "grandes", "academias", "escuelas", "cursos", "pros", "contras", "opcion", "tamano", "trato", "titulacion", "gestion", "seguimiento", "profesorado",
}
_SUFIJOS_COMUNES = ("cion", "sion", "dad", "tud", "ncia", "miento", "logia", "umbre", "aje")


def _limpiar(nombre: str) -> str:
    """Quita markdown, paréntesis finales, dos puntos y signos sueltos del nombre."""
    n = re.sub(r"[*_`]", "", nombre)
    n = re.split(r"\s+[(\[]", n, maxsplit=1)[0]
    return n.strip(" :—–-.,;·\"'«»¿?¡!()[]")


def _parece_marca(nombre: str, *, enlazada: bool = False) -> bool:
    if not nombre or len(nombre) < 2 or len(nombre) > 60 or "," in nombre:
        return False
    palabras = nombre.split()
    if len(palabras) > _MAX_PALABRAS or not any(c.isalpha() for c in nombre):
        return False
    n = normalize(nombre)
    norm_palabras = n.split()
    if not norm_palabras or norm_palabras[0] in _INICIOS_NO_MARCA or n in _NO_MARCAS:
        return False
    if not (nombre[0].isupper() or nombre[0].isdigit()):
        return False
    if all(p in _PALABRAS_GENERICAS | _INICIOS_NO_MARCA | _NO_MARCAS for p in norm_palabras):
        return False
    if re.search(r"\d{1,2}[:h]\d{2}|\b\d+\s*(?:€|eur|euros|min|minutos|horas|semanas|meses)\b", nombre.lower()):
        return False
    if enlazada:
        return True
    primera = norm_palabras[0]
    if len(palabras) > 1 and (primera in _NO_MARCAS or primera.endswith(_SUFIJOS_COMUNES)):
        return False  # «Atención y seguimiento», «Tamaño del grupo»: encabezados de criterios, no marcas
    if len(palabras) == 1:
        w = norm_palabras[0]
        camel = any(c.isupper() for c in nombre[1:]) or any(c.isdigit() for c in nombre)
        return camel or not (w.endswith(_SUFIJOS_COMUNES) or w in _NO_MARCAS or (w.endswith("s") and len(w) > 5))
    minusculas = [p for p in palabras if p[0].islower() and normalize(p) not in _CONECTORES]
    return len(minusculas) <= (1 if len(palabras) >= 3 else 0) and sum(normalize(p) in _CONECTORES for p in palabras) <= 1


def _dominio_de(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def _candidatas_de(texto: str) -> list[tuple[str, str]]:
    """(nombre, dominio) de cada candidata de una respuesta. El dominio solo si el enlace o el texto lo dan."""
    out: list[tuple[str, str]] = []
    for m in _ENLACE.finditer(texto):
        etiqueta, url = m.group(1), m.group(2)
        dom = _dominio_de(url)
        dm = _DOMINIO.match(etiqueta.strip())
        nombre = dm.group(1).lower() if dm else _limpiar(etiqueta)
        if dm or _parece_marca(nombre, enlazada=True):
            out.append((nombre, dom))
    for m in _NEGRITA.finditer(texto):
        for trozo in re.split(r"\s+/\s+|\s+(?:y|o|e)\s+(?=[A-ZÁÉÍÓÚÑ])", m.group(1)):
            nombre = _limpiar(trozo)
            dm = _DOMINIO.match(nombre)
            if dm:
                out.append((dm.group(1).lower(), dm.group(1).lower()))
            elif _parece_marca(nombre):
                out.append((nombre, ""))
    return out


def _conocidos(marcas: Sequence[Marca], extra: Sequence[str]) -> tuple[set[str], set[str]]:
    nombres: set[str] = set()
    dominios: set[str] = set()
    for m in marcas:
        nombres.add(normalize(m.nombre))
        nombres.update(normalize(a) for a in m.alias)
        if m.dominio:
            dominios.add(m.dominio.lower().removeprefix("www."))
    nombres.update(normalize(e) for e in extra if e)
    return {n for n in nombres if n}, dominios


def descubrir(
    ejecuciones: pd.DataFrame,
    marcas: Sequence[Marca],
    *,
    excluir: Sequence[str] = (),
    limite: int = MAX_CANDIDATAS,
) -> list[dict[str, Any]]:
    """Marcas citadas en las respuestas y ausentes de `marcas`, de más a menos apariciones.

    Cada elemento: `nombre`, `apariciones` (ejecuciones distintas), `motores`, `dominio` (o ""), `evidencia_ids`.
    `ejecuciones` es el DataFrame de `geo.loader.load_ejecuciones` (columnas `ejecucion_id`, `motor`, `respuesta`).
    """
    if ejecuciones is None or len(ejecuciones) == 0:
        return []
    conocidos, doms_conocidos = _conocidos(marcas, excluir)
    por_clave: dict[str, dict[str, Any]] = {}
    for _, r in ejecuciones.iterrows():
        eid, motor, texto = str(r["ejecucion_id"]), str(r["motor"]), str(r["respuesta"])
        vistas: set[str] = set()
        for nombre, dom in _candidatas_de(texto):
            clave = normalize(nombre)
            if not clave or clave in conocidos or (dom and dom in doms_conocidos):
                continue
            if any(c == clave or (len(c) >= 5 and (c in clave.split() or clave in c.split())) for c in conocidos):
                continue  # la marca conocida con otro formato del nombre
            if clave in vistas:
                continue
            vistas.add(clave)
            e = por_clave.setdefault(clave, {"nombre": nombre, "dominio": "", "motores": set(), "ids": []})
            e["motores"].add(motor)
            e["ids"].append(eid)
            if dom and not e["dominio"] and _DOMINIO.match(dom):
                e["dominio"] = dom
            if _DOMINIO.match(nombre):
                e["dominio"] = nombre
    # Una candidata que es solo un dominio se funde con la que tiene nombre y ese mismo dominio
    con_nombre = {e["dominio"]: c for c, e in por_clave.items() if e["dominio"] and not _DOMINIO.match(e["nombre"])}
    for clave, e in list(por_clave.items()):
        if _DOMINIO.match(e["nombre"]) and e["dominio"] in con_nombre:
            base = por_clave[con_nombre[e["dominio"]]]
            base["motores"] |= e["motores"]
            base["ids"] += e["ids"]
            del por_clave[clave]
    out = [
        {"nombre": e["nombre"], "apariciones": len(set(e["ids"])), "motores": sorted(e["motores"]), "dominio": e["dominio"],
         "evidencia_ids": sorted(set(e["ids"]))}
        for e in por_clave.values()
    ]
    out.sort(key=lambda c: (-c["apariciones"], -len(c["motores"]), normalize(c["nombre"])))
    return out[:limite]


# ---------------------------------------------------------------- filtro con el modelo (una sola llamada barata)

MAX_EXTRACTOS = 30
CARACTERES_POR_EXTRACTO = 1500
AVISO_SIN_FILTRO = "No se ha podido filtrar con el modelo: se muestra la lista automática, que puede incluir nombres que no son marcas."


class _MarcaFiltrada(BaseModel):
    nombre: str
    variantes: list[str] = Field(default_factory=list)
    dominio: str | None = ""


class _Filtrado(BaseModel):
    marcas: list[_MarcaFiltrada] = Field(default_factory=list)


def _contiene(texto_norm: str, nombre: str) -> bool:
    n = normalize(nombre)
    return len(n) >= 3 and re.search(r"(?<![a-z0-9])" + re.escape(n) + r"(?![a-z0-9])", texto_norm) is not None


def _reunir(filtrado: _Filtrado, heuristicas: list[dict[str, Any]], ejecuciones: pd.DataFrame, conocidos: set[str], limite: int) -> list[dict[str, Any]]:
    """Cuenta las apariciones de cada marca filtrada en las respuestas (nombre y variantes) y suma las de las candidatas que agrupa."""
    textos = [(str(r["ejecucion_id"]), str(r["motor"]), normalize(str(r["respuesta"]))) for _, r in ejecuciones.iterrows()]
    por_nombre = {normalize(c["nombre"]): c for c in heuristicas}
    out: dict[str, dict[str, Any]] = {}
    for m in filtrado.marcas:
        nombre = m.nombre.strip()
        clave = normalize(nombre)
        if not clave or clave in conocidos:
            continue
        nombres = [nombre, *[v for v in m.variantes if v and v.strip()]]
        ids: set[str] = set()
        motores: set[str] = set()
        dominio = (m.dominio or "").strip()
        for n in nombres:
            h = por_nombre.get(normalize(n))
            if h:
                ids.update(h["evidencia_ids"])
                motores.update(h["motores"])
                dominio = dominio or h["dominio"]
        for eid, motor, txt in textos:
            if any(_contiene(txt, n) for n in nombres):
                ids.add(eid)
                motores.add(motor)
        if not ids:
            continue  # no aparece en ninguna respuesta: el modelo se lo ha inventado
        previo = out.get(clave)
        if previo:
            previo["evidencia_ids"] = sorted(set(previo["evidencia_ids"]) | ids)
            previo["motores"] = sorted(set(previo["motores"]) | motores)
            previo["apariciones"] = len(previo["evidencia_ids"])
        else:
            out[clave] = {"nombre": nombre, "apariciones": len(ids), "motores": sorted(motores), "dominio": dominio, "evidencia_ids": sorted(ids)}
    res = sorted(out.values(), key=lambda c: (-c["apariciones"], -len(c["motores"]), normalize(c["nombre"])))
    return res[:limite]


def descubrir_filtrado(
    ejecuciones: pd.DataFrame,
    marcas: Sequence[Marca],
    *,
    excluir: Sequence[str] = (),
    sector: str = "",
    provider: str | None = None,
    model: str | None = None,
    use_cache: bool = True,
    limite: int = MAX_CANDIDATAS,
) -> tuple[list[dict[str, Any]], str | None]:
    """Lista heurística filtrada por UNA llamada al modelo del juez (cacheada): deja solo marcas reales, agrupa variantes y recupera
    las que la heurística pierde si aparecen en el texto. Devuelve `(candidatas, aviso)`; si la llamada falla, la lista heurística con aviso."""
    import json

    from geo import llm as _llm

    heuristicas = descubrir(ejecuciones, marcas, excluir=excluir, limite=60)
    if not heuristicas or ejecuciones is None or len(ejecuciones) == 0:
        return heuristicas[:limite], None
    conocidos, _ = _conocidos(marcas, excluir)
    extractos = [
        {"id": str(r["ejecucion_id"]), "texto": str(r["respuesta"])[:CARACTERES_POR_EXTRACTO]}
        for _, r in ejecuciones.head(MAX_EXTRACTOS).iterrows()
    ]
    datos = {
        "sector": sector,
        "marcas_monitorizadas": [m.nombre for m in marcas],
        "candidatas": [{"nombre": c["nombre"], "apariciones": c["apariciones"], "dominio": c["dominio"]} for c in heuristicas],
        "extractos": extractos,
    }
    try:
        from geo.study.common import prompt_text

        filtrado = _llm.complete_json(
            prompt_text("discovery_v1"),
            "Filtra las marcas candidatas de este estudio:\n<datos>" + json.dumps(datos, ensure_ascii=False) + "</datos>",
            _Filtrado,
            model=model,
            prompt_version="discovery_v1",
            mock_builder=lambda: _Filtrado(marcas=[_MarcaFiltrada(nombre=c["nombre"], dominio=c["dominio"]) for c in heuristicas]),
            provider=provider,
            use_cache=use_cache,
        )
        return _reunir(filtrado, heuristicas, ejecuciones, conocidos, limite), None
    except Exception:
        if _llm.is_mock_provider(provider):
            return heuristicas[:limite], None
        return heuristicas[:limite], AVISO_SIN_FILTRO
