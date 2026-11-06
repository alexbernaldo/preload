"""Servidor HTTP falso compatible con la API de OpenRouter para tests y desarrollo.

Uso: python scripts/fake_openrouter.py --port 8763

Rutas: GET /models, GET /key, POST /chat/completions, POST /_config (marcas que citan los motores).
Fallos (variable de entorno FAKE_OR_FAIL, leída en cada petición): 401 | 402 | 429_once | 500_always | 500_once | bad_json.
Retraso opcional por petición: FAKE_OR_DELAY_MS.
Cortes por longitud: FAKE_OR_FINISH=length. Enlaces de redirección de Gemini: FAKE_OR_VERTEX=1 (o sin_titulo). Respuesta vacía de Gemini: FAKE_OR_EMPTY=1. Peticiones recibidas: GET /_requests.
Modelo que declara la respuesta (distinto del pedido, como hace OpenRouter al enrutar): FAKE_OR_RESPOND_MODEL.

Respuestas estructuradas (cuando la petición lleva mensaje de sistema o response_format json):
- juez (marcas_detectadas), y cualquier prompt cuya versión aparece en el texto (intake_v1, strategy_v1, ...):
  tests/fixtures/fake_openrouter/<prompt_version>.json (si falta: {}).
- brands_v1, prompt_bank_v1 y sources_v1: se generan a partir de los datos de la petición (<datos>...</datos>)
  y de las fixtures brands_v1.json, prompt_bank_v1.json y sources_v1.json.
Respuestas de motor (petición sin mensaje de sistema ni response_format): texto que menciona marcas, con citas
`url_citation` (o `citations` de nivel superior para perplexity/*) cuando la petición activa la búsqueda web.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import threading
import time
import unicodedata
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

PORT_DEFAULT = 8763
ROOT = Path(__file__).resolve().parent.parent

_lock = threading.Lock()
_call_counter = {"n": 0, "errores_500": 0}
_requests: list[dict] = []  # cuerpos de las peticiones de chat recibidas (GET /_requests), para comprobar qué se envía
_config: dict = {"marcas": []}

KNOWN_VERSIONS = [
    "brands_v1",
    "prompt_bank_v1",
    "prompt_bank_v2",
    "discovery_v1",
    "sources_v1",
    "intake_v1",
    "strategy_v1",
    "writer_client_v1",
    "writer_prospect_v1",
    "compliance_v1",
    "judge_v1",
]

MODELS = [
    ("fake/model", "Fake Model", 8192, "0.0000001", "0.0000002"),
    ("google/gemini-2.5-flash", "Gemini Flash", 1000000, "0.0000001", "0.0000004"),
    ("openai/gpt-4o-mini", "GPT-4o mini", 128000, "0.00000015", "0.0000006"),
    ("anthropic/claude-haiku-4.5", "Claude Haiku 4.5", 200000, "0.000001", "0.000005"),
    ("anthropic/claude-sonnet-4.5", "Claude Sonnet 4.5", 200000, "0.000003", "0.000015"),
    ("perplexity/sonar", "Perplexity Sonar", 128000, "0.000001", "0.000001"),
]


# Precio por búsqueda web que declara el catálogo (en USD) para algunos modelos.
WEB_SEARCH = {"openai/gpt-4o-mini": "0.01", "google/gemini-2.5-flash": "0.014", "anthropic/claude-haiku-4.5": "0.01", "perplexity/sonar": "0.005"}


def reset_state() -> None:
    """Reinicia los contadores (para tests que reutilizan el servidor)."""
    with _lock:
        _call_counter["n"] = 0
        _call_counter["errores_500"] = 0
        _requests.clear()
        _config["marcas"] = []


def _fail_mode() -> str | None:
    return os.environ.get("FAKE_OR_FAIL")


def _fixtures_dir() -> Path:
    env = os.environ.get("FAKE_OR_FIXTURES")
    return Path(env) if env else ROOT / "tests" / "fixtures" / "fake_openrouter"


def _load_fixture(prompt_version: str) -> dict:
    path = _fixtures_dir() / f"{prompt_version}.json"
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def _norm(text: str) -> str:
    t = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def _slug(text: str) -> str:
    return _norm(text).replace(" ", "-") or "marca"


def _domain(url: str) -> str:
    raw = (url or "").strip()
    if not raw:
        return ""
    if "://" not in raw:
        raw = "https://" + raw
    host = (urlparse(raw).netloc or "").lower()
    return host[4:] if host.startswith("www.") else host


def _datos(messages_or_text) -> dict:
    if isinstance(messages_or_text, list):
        texts = [m.get("content", "") for m in reversed(messages_or_text) if m.get("role") == "user"]
        texts.append(" ".join(m.get("content", "") for m in messages_or_text if isinstance(m.get("content", ""), str)))
    elif isinstance(messages_or_text, str):
        texts = [messages_or_text]
    else:
        texts = []

    for text in texts:
        for m in reversed(list(re.finditer(r"<datos>((?:(?!<datos>).)*?)</datos>", text, re.DOTALL))):
            try:
                obj = json.loads(m.group(1).strip())
                if isinstance(obj, dict):
                    return obj
            except Exception:
                continue
    return {}


_USER_OPENERS = (  # arranque del mensaje de usuario que construye cada paso del análisis
    ("Extrae la FichaMarca", "intake_v1"),
    ("Genera los objetivos y acciones", "strategy_v1"),
    ("Redacta los bloques narrativos", "writer_client_v1"),
    ("Redacta la propuesta de captación", "writer_prospect_v1"),
    ("Filtra las marcas candidatas", "discovery_v1"),
    ("Revisa el siguiente texto y devuelve las incidencias normativas", "compliance_v1"),
)


def _detect_prompt_version(messages) -> str:
    text = " ".join(m.get("content", "") for m in messages if isinstance(m.get("content", ""), str))
    for opener, pv in _USER_OPENERS:
        if opener in text:
            return pv
    for pv in KNOWN_VERSIONS:
        if pv in text:
            return pv
    low = text.lower()
    if "marcas_detectadas" in low:
        return "judge_v1"
    if "plan" in low and "estrateg" in low:
        return "strategy_v1"
    if "propuesta" in low or "redact" in low:
        return "writer_client_v1"
    if "compliance" in low or "revisor" in low:
        return "compliance_v1"
    if "intake" in low or "brief" in low:
        return "intake_v1"
    return "intake_v1"


# ---------------------------------------------------------------- generadores estructurados


def _gen_writer_prospect(payload: dict) -> dict:
    """Narrativa del modo prospecto con las cifras que recibe (gancho, 3 hallazgos, 3 acciones y un correo de 120-180 palabras)."""
    ficha = payload.get("ficha") or {}
    ms = payload.get("metrics_summary") or {}
    marca = str(ficha.get("marca") or "la marca")
    ap = round(float(ms.get("tasa_aparicion_espontanea", 0.0)) * 100.0, 1)
    sc = ms.get("score_espontaneo", 0.0)
    hallazgos = payload.get("hallazgos_top3") or []
    acciones = payload.get("acciones_top3") or []
    por_motor = ", ".join(f"{m} {round(v.get('tasa_aparicion', 0) * 100, 1)} %" for m, v in (ms.get("por_motor_espontanea") or {}).items())
    gancho = f"{marca} aparece solo en el {ap} % de las consultas espontáneas de los asistentes de IA, con un score de {sc} puntos" + (f": {por_motor}." if por_motor else ".")
    oportunidad = "\n\n".join(f"{i}. {h.get('titulo', '')}: {h.get('descripcion', '')}" for i, h in enumerate(hallazgos, 1))
    que = "\n\n".join(f"{i}. {a.get('titulo', '')}: {a.get('descripcion', '')}" for i, a in enumerate(acciones, 1))
    cuerpo = (
        f"Estimado equipo de {marca}: hemos estudiado cómo recomiendan los asistentes de IA a las marcas de su sector. "
        f"Su marca aparece en el {ap} % de las consultas sin marca. Los asistentes responden a miles de decisiones de compra cada día "
        "y las marcas que aparecen en esas respuestas ganan consideración antes de que el cliente visite ninguna web. "
        "Hemos preparado un diagnóstico con las respuestas reales de ChatGPT, Gemini, Perplexity y Claude, que muestra dónde "
        "aparece su marca, dónde no y qué fuentes usan los asistentes para recomendar. Además proponemos tres acciones concretas, "
        "ordenadas por impacto y esfuerzo, para mejorar su presencia de forma gradual y medible. No prometemos resultados: "
        "proponemos medir, actuar y volver a medir. Si les parece bien, podemos presentarles el informe completo con sus evidencias "
        "en una reunión breve esta semana. Quedamos a su disposición para cualquier duda sobre el método o los datos."
    )
    firma = payload.get("firma") or {}
    consultor, agencia = str(firma.get("consultor") or ""), str(firma.get("agencia") or "Reload")
    quien = consultor or f"el equipo de {agencia}"
    if quien.lower().startswith("equipo "):
        quien = "el " + quien[0].lower() + quien[1:]
    cuerpo = f"Les escribe {quien}. " + cuerpo
    if firma.get("consultor"):
        cuerpo += f"{chr(10)}{chr(10)}Un saludo,{chr(10)}{firma['consultor']}"
        if str(firma.get("agencia", "")).lower() not in str(firma["consultor"]).lower():
            cuerpo += f"{chr(10)}{firma.get('agencia', '')}"
    return {"gancho": gancho, "oportunidad": oportunidad, "que_hariamos": que,
            "correo_comercial": f"**Asunto:** Auditoría de visibilidad de {marca} en asistentes de IA\n\n{cuerpo}"}


def _gen_discovery(payload: dict) -> dict:
    """Filtro de candidatas: se queda con todas salvo los encabezados evidentes y agrupa «X (Online…)» con «X»."""
    ruido = {"recursos", "atencion", "metodologia", "precios", "horarios"}
    nombres: dict[str, dict] = {}
    for c in payload.get("candidatas") or []:
        nombre = str(c.get("nombre", ""))
        base = re.sub(r"\s*\(.*$", "", nombre).strip()
        if not base or base.lower() in ruido:
            continue
        e = nombres.setdefault(base.lower(), {"nombre": base, "variantes": [], "dominio": c.get("dominio") or ""})
        if nombre != base:
            e["variantes"].append(nombre)
    return {"marcas": list(nombres.values())}


def _gen_brands(payload: dict) -> dict:
    ficha = payload.get("ficha") or {}
    limites = payload.get("limites") or {}
    fix = _load_fixture("brands_v1")
    pool = fix.get("pool") or []
    marca = str(ficha.get("marca") or "Marca del proyecto")
    web = _domain(str(ficha.get("web") or "")) or f"{_slug(marca)}.example"
    out = [
        {
            "nombre": marca,
            "nivel": "foco",
            "rol": "MARCA DEL BRIEF",
            "dominio": web,
            "alias": [marca.split()[0]] if " " in marca else [],
            "motivo": "Marca del proyecto.",
            "fuente_url": f"https://{web}/",
        }
    ]
    usados = {_norm(marca)}
    for c in ficha.get("competidores_declarados") or []:
        if _norm(c) in usados:
            continue
        usados.add(_norm(c))
        out.append(
            {
                "nombre": c,
                "nivel": "foco",
                "rol": "competidor declarado",
                "dominio": f"{_slug(c)}.example",
                "alias": [],
                "motivo": "Declarado en el brief.",
                "fuente_url": f"https://{_slug(c)}.example/",
            }
        )
    max_total = int(limites.get("max_total") or 12)
    for i, p in enumerate(pool):
        if len(out) >= max_total + 2:
            break
        if _norm(p["nombre"]) in usados:
            continue
        usados.add(_norm(p["nombre"]))
        out.append(
            {
                "nombre": p["nombre"],
                "nivel": "foco" if i < 3 else "contexto",
                "rol": "líder de mercado" if i == 0 else "competidor detectado",
                "dominio": p["dominio"],
                "alias": list(p.get("alias") or []),
                "motivo": "Aparece en el mercado indicado.",
                "fuente_url": f"https://{p['dominio']}/",
            }
        )
    with _lock:
        # Las respuestas de motor posteriores citan las marcas de la propuesta.
        _config["marcas"] = [
            {"nombre": m["nombre"], "dominio": m.get("dominio") or f"{_slug(m['nombre'])}.example"}
            for m in out
        ]
    return {"marcas": out}


def _gen_bank(payload: dict) -> dict:
    ficha = payload.get("ficha") or {}
    fix = _load_fixture("prompt_bank_v1")
    limpio = lambda t: re.sub(r"\s+", " ", re.sub(r"\([^)]*\)", "", str(t or ""))).strip().lower()  # noqa: E731
    sector = limpio(ficha.get("subsector")) or limpio(ficha.get("sector")) or "este sector"  # granularidad del brief
    servicios = ficha.get("servicios_prioritarios") or []
    servicio = str(servicios[0]).lower() if servicios else sector
    plantillas = []
    for t in fix.get("plantillas") or []:
        item = dict(t)
        item["plantilla"] = str(t["plantilla"]).replace("{sector}", sector).replace("{servicio}", servicio)
        plantillas.append(item)
    if os.environ.get("FAKE_OR_BANK_BAD"):
        # plantilla espontánea que nombra la marca del proyecto: el código debe rechazarla
        plantillas.append(
            {
                "familia": "DG",
                "prioridad": "P1",
                "uso": "Publicable",
                "instanciacion": "generico",
                "plantilla": f"¿Es {ficha.get('marca', 'esta marca')} la mejor opción de {sector}?",
            }
        )
    return {"plantillas": plantillas}


def _gen_sources(payload: dict) -> dict:
    overrides = _load_fixture("sources_v1").get("overrides") or {}
    kw = [
        (("facebook", "instagram", "reddit", "foro", "youtube", "tiktok"), "Red social / foro"),
        (("opiniones", "resenas", "trustpilot", "valoraciones"), "Plataforma de reseñas"),
        (("gob", "colegio", "sociedad", "universidad", "ranking", "asociacion"), "Ranking / institución"),
        (("directorio", "comparador", "guia", "buscador", "listado"), "Directorio / comparador"),
        (("diario", "periodico", "noticias", "revista", "prensa", "economia"), "Medio"),
    ]
    res = []
    for d in payload.get("dominios") or []:
        tipo = overrides.get(d)
        if not tipo:
            low = _norm(d)
            tipo = next((t for ks, t in kw if any(k in low for k in ks)), "Directorio / comparador")
        res.append({"dominio": d, "tipo": tipo})
    return {"dominios": res}


def _gen_judge(text_all: str) -> dict:
    payload = _datos(text_all)
    marcas = payload.get("marcas_detectadas", [])
    fragmento = payload.get("fragmento", "")
    cita = (fragmento or "")[:80]
    return {
        "juicios": [
            {
                "marca": mk.get("marca") if isinstance(mk, dict) else str(mk),
                "tipo_mencion": "Comparación neutra",
                "fuerza": 1,
                "sentimiento": "neutro",
                "cita_textual": (mk.get("fragmento_detectado") or cita)[:80] if isinstance(mk, dict) else cita,
            }
            for mk in marcas
        ]
    }


# ---------------------------------------------------------------- respuestas de motor

TERCEROS = [
    "directorio-sector.example",
    "diario-economia.example",
    "opiniones-clientes.example",
    "foro-consumidores.example",
    "guia-profesionales.example",
]


def _engine_brands() -> list[dict]:
    with _lock:
        marcas = list(_config["marcas"])
    if marcas:
        return marcas
    pool = _load_fixture("brands_v1").get("pool") or []
    return [{"nombre": p["nombre"], "dominio": p["dominio"]} for p in pool] or [
        {"nombre": "Marca Alfa", "dominio": "marca-alfa.example"},
        {"nombre": "Marca Beta", "dominio": "marca-beta.example"},
        {"nombre": "Marca Gamma", "dominio": "marca-gamma.example"},
    ]


def _gen_engine(model: str, prompt: str, web: bool) -> tuple[str, list[str]]:
    marcas = _engine_brands()
    seed = zlib.crc32(f"{model}|{prompt}".encode("utf-8"))
    mencionadas = [m for m in marcas if _norm(m["nombre"]) in _norm(prompt)]
    resto = [m for m in marcas if m not in mencionadas]
    if resto:
        k = seed % len(resto)
        resto = resto[k:] + resto[:k]
    elegidas = (mencionadas + resto)[: max(3, len(mencionadas))]
    lineas = []
    for i, m in enumerate(elegidas, start=1):
        adj = ("la opción más recomendable", "una alternativa muy bien valorada", "una opción sólida")[min(i - 1, 2)]
        lineas.append(f"{i}. {m['nombre']}: {adj}.")
    texto = "Según las fuentes consultadas, estas son las opciones más relevantes:\n" + "\n".join(lineas)
    urls = []
    if web:
        for m in elegidas[:2]:
            dom = m.get("dominio") or f"{_slug(m['nombre'])}.example"
            urls.append(f"https://www.{dom}/")
        urls.append(f"https://{TERCEROS[seed % len(TERCEROS)]}/articulo-{seed % 97}")
    return texto, urls


# ---------------------------------------------------------------- servidor


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, obj, headers=None):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/models":
            models = [
                {
                    "id": mid,
                    "name": name,
                    "context_length": ctx,
                    "pricing": {"prompt": pin, "completion": pout, **({"web_search": WEB_SEARCH[mid]} if mid in WEB_SEARCH else {})},
                }
                for mid, name, ctx, pin, pout in MODELS
            ]
            self._send(200, {"data": models})
            return
        if path == "/_requests":
            with _lock:
                self._send(200, {"peticiones": list(_requests)})
            return
        if path == "/key":
            self._send(200, {"data": {"label": "test-key", "usage": 0.0, "limit": 10.0, "is_free_tier": True}})
            return
        self._send(404, {"error": {"code": 404, "message": "not found"}})

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length) if length else b""
        try:
            obj = json.loads(raw)
            return obj if isinstance(obj, dict) else {}
        except Exception:
            return {}

    def do_POST(self):
        path = urlparse(self.path).path
        if path == "/_config":
            req = self._read_json()
            with _lock:
                _config["marcas"] = [
                    {"nombre": m["nombre"], "dominio": m.get("dominio") or f"{_slug(m['nombre'])}.example"}
                    for m in req.get("marcas", [])
                ]
            self._send(200, {"ok": True, "marcas": len(_config["marcas"])})
            return
        if path != "/chat/completions":
            self._send(404, {"error": {"code": 404, "message": "not found"}})
            return

        # Se lee siempre el cuerpo antes de responder, también en los modos de error: cerrar la conexión con datos sin leer
        # provoca un RST y el cliente puede perder la respuesta («connection reset by peer»).
        req = self._read_json()
        with _lock:
            _requests.append(req)

        delay = os.environ.get("FAKE_OR_DELAY_MS")
        if delay:
            time.sleep(int(delay) / 1000.0)

        mode = _fail_mode()
        if mode == "429_once":
            with _lock:
                _call_counter["n"] += 1
                primera = _call_counter["n"] == 1
            if primera:
                self._send(429, {"error": {"code": 429, "message": "rate limited"}})
                return
        if mode == "429_retry_after":  # primera llamada: 429 con Retry-After de 7 s
            with _lock:
                _call_counter["n"] += 1
                primera = _call_counter["n"] == 1
            if primera:
                self._send(429, {"error": {"code": 429, "message": "rate limited"}}, {"Retry-After": "7"})
                return
        if mode == "500_once":
            with _lock:
                _call_counter["errores_500"] += 1
                primera = _call_counter["errores_500"] == 1
            if primera:
                self._send(500, {"error": {"code": 500, "message": "server error"}})
                return
        if mode == "401":
            self._send(401, {"error": {"code": 401, "message": "invalid key"}})
            return
        if mode == "402":
            self._send(402, {"error": {"code": 402, "message": "no credits"}})
            return
        if mode == "500_always":
            self._send(500, {"error": {"code": 500, "message": "server error"}})
            return
        if mode == "bad_json":
            body = b"{not valid json"
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        model = req.get("model", "fake/model")
        messages = req.get("messages", [])
        text_all = " ".join(m.get("content", "") for m in messages if isinstance(m.get("content", ""), str))
        web = bool(req.get("plugins")) or str(model).startswith("perplexity/")
        structured = bool(req.get("response_format")) or any(m.get("role") == "system" for m in messages)

        extra: dict = {}
        message: dict = {"role": "assistant"}
        usage = {"prompt_tokens": 10, "completion_tokens": 5, "cost": 0.0001}
        if structured:
            if "marcas_detectadas" in text_all:
                result = _gen_judge(text_all)
            else:
                pv = _detect_prompt_version(messages)
                payload = _datos(messages)
                if pv == "brands_v1":
                    result = _gen_brands(payload)
                elif pv.startswith("prompt_bank"):
                    result = _gen_bank(payload)
                elif pv == "sources_v1":
                    result = _gen_sources(payload)
                elif pv == "discovery_v1":
                    result = _gen_discovery(payload)
                elif pv.startswith("writer_prospect"):
                    result = _gen_writer_prospect(payload)
                else:
                    result = _load_fixture(pv)
            message["content"] = json.dumps(result, ensure_ascii=False)
            if web:
                urls = [f"https://{TERCEROS[0]}/fuente"]
                message["annotations"] = [{"type": "url_citation", "url_citation": {"url": u}} for u in urls]
        else:
            prompt = next((m.get("content", "") for m in reversed(messages) if m.get("role") == "user"), "")
            texto, urls = _gen_engine(str(model), str(prompt), web)
            if os.environ.get("FAKE_OR_EMPTY") and str(model).startswith("google/"):
                texto = ""  # Gemini con un motor externo: acaba en tool_calls y sin texto
            message["content"] = texto
            usage = {
                "prompt_tokens": 120 + len(prompt) // 4,
                "completion_tokens": max(1, len(texto) // 4),
                "cost": 0.0012,
            }
            if urls:
                if str(model).startswith("perplexity/"):
                    extra["citations"] = urls
                elif os.environ.get("FAKE_OR_VERTEX") and str(model).startswith("google/"):
                    # Gemini: enlaces de redirección del grounding; el título es el dominio salvo en FAKE_OR_VERTEX=sin_titulo
                    sin = os.environ.get("FAKE_OR_VERTEX") == "sin_titulo"
                    message["annotations"] = [
                        {"type": "url_citation", "url_citation": {"url": f"https://vertexaisearch.cloud.google.com/grounding-api-redirect/{i}",
                                                                   "title": "" if sin else _domain(u)}}
                        for i, u in enumerate(urls)
                    ]
                else:
                    message["annotations"] = [
                        {"type": "url_citation", "url_citation": {"url": u, "title": _domain(u)}} for u in urls
                    ]

        resp_obj = {"id": "fake-1", "model": os.environ.get("FAKE_OR_RESPOND_MODEL") or model, "choices": [{"message": message, "finish_reason": "length" if (os.environ.get("FAKE_OR_FINISH") == "length" and not structured) else ("tool_calls" if (os.environ.get("FAKE_OR_EMPTY") and not message.get("content")) else "stop")}], "usage": usage, **extra}
        self._send(200, resp_obj)

    def log_message(self, *args):
        return


def make_server(port: int = 0, host: str = "127.0.0.1") -> ThreadingHTTPServer:
    """Crea el servidor (port=0: puerto libre). Llamar a serve_forever() en un hilo o en el proceso principal."""
    class _Servidor(ThreadingHTTPServer):
        # La cola de conexiones pendientes por defecto es de 5: con 8 peticiones simultáneas (juez) Windows reseteaba
        # alguna conexión (WinError 10054) y el test veía «error de red» en lugar del error esperado.
        request_queue_size = 256

    httpd = _Servidor((host, port), Handler)
    httpd.daemon_threads = True
    return httpd


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=PORT_DEFAULT)
    args = parser.parse_args()
    httpd = make_server(args.port)
    print(f"fake_openrouter listening on {args.port}")
    httpd.serve_forever()


if __name__ == "__main__":
    main()
