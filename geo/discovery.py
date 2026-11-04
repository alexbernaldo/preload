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
    if re.search(r"\d{1,2}[:h]\d{2}|\d+\s*(?:€|eur|euros|min|minutos|horas|semanas|meses)", nombre.lower()):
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
