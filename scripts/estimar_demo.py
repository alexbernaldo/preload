"""Estimación del coste de la demo con los modelos recomendados por rol (contando la búsqueda web de cada consulta).

Uso:
    python scripts/estimar_demo.py                      # con el catálogo guardado en docs/catalogo_modelos_demo.json
    python scripts/estimar_demo.py --online             # descarga antes el catálogo público (GET /models, sin clave ni gasto)
    python scripts/estimar_demo.py --instancias-p1 38 --instancias 52 --usd-eur 0.92

Las cifras son una estimación: los tokens por llamada son los mismos que usa la aplicación en su propia estimación
(`geo/study/runner.py`, `geo/orchestrator.py`). El coste real lo informa OpenRouter en cada respuesta.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
SNAPSHOT = ROOT / "docs" / "catalogo_modelos_demo.json"

# Reparto recomendado por rol (ids del catálogo de OpenRouter).
ROLES: dict[str, str] = {
    "ENGINE_MODEL_CHATGPT": "openai/gpt-6.1-terra",
    "ENGINE_MODEL_GEMINI": "google/gemini-3.8-flash",
    "ENGINE_MODEL_CLAUDE": "anthropic/claude-haiku-5.5",
    "ENGINE_MODEL_PERPLEXITY": "perplexity/sonar",
    "LLM_MODEL": "anthropic/claude-haiku-5.5",            # juez, ficha, revisor y clasificación de fuentes
    "LLM_MODEL_PROPOSER": "anthropic/claude-haiku-5.5",   # propuesta de marcas (con búsqueda web) y banco de prompts
    "LLM_MODEL_WRITER": "anthropic/claude-sonnet-5.5",    # estrategia y redacción
}
MOTORES = {"ChatGPT": "ENGINE_MODEL_CHATGPT", "Gemini": "ENGINE_MODEL_GEMINI", "Claude": "ENGINE_MODEL_CLAUDE", "Perplexity": "ENGINE_MODEL_PERPLEXITY"}

# Tokens por llamada (entrada, salida): iguales a los de la estimación de la aplicación.
TOK_MOTOR = (1800, 800)
TOK_SALIDA_MOTOR = 1500
TOK_MOTOR_NATIVO = (200, 1500)  # Perplexity ya integra la búsqueda
TOK_JUEZ = (850, 180)
FIJOS: list[tuple[str, str, int, tuple[int, int], int]] = [  # (paso, rol, llamadas, tokens, búsquedas web)
    ("Propuesta de marcas (con búsqueda web, 1 reintento)", "LLM_MODEL_PROPOSER", 2, (3000, 1500), 2),
    ("Banco de prompts (1 corrección)", "LLM_MODEL_PROPOSER", 2, (2500, 2500), 0),
    ("Clasificación de fuentes (2 lotes)", "LLM_MODEL", 2, (900, 700), 0),
    ("Ficha del brief", "LLM_MODEL", 1, (3000, 1000), 0),
    ("Estrategia y plan", "LLM_MODEL_WRITER", 1, (9000, 4500), 0),
    ("Redacción (con una reescritura)", "LLM_MODEL_WRITER", 2, (8000, 3000), 0),
    ("Revisión normativa (3 pasadas)", "LLM_MODEL", 3, (8000, 100), 0),
]


def cargar_catalogo(online: bool) -> dict[str, dict]:
    if online:
        import truststore

        truststore.inject_into_ssl()
        import requests

        datos = requests.get("https://openrouter.ai/api/v1/models", timeout=60).json()["data"]  # catálogo público, sin clave
        necesarios = set(ROLES.values())
        snap = {}
        for m in datos:
            if m["id"] in necesarios:
                p = m["pricing"]
                snap[m["id"]] = {"prompt": float(p["prompt"]), "completion": float(p["completion"]), "web_search": float(p.get("web_search") or 0)}
        SNAPSHOT.write_text(json.dumps({"fecha": date.today().isoformat(), "fuente": "https://openrouter.ai/api/v1/models", "precios_usd_por_token": snap}, indent=2) + "\n", encoding="utf-8")
    return json.loads(SNAPSHOT.read_text(encoding="utf-8"))["precios_usd_por_token"]


def coste(cat: dict[str, dict], rol: str, tokens: tuple[int, int], busquedas: int = 0) -> float:
    p = cat[ROLES[rol]]
    return tokens[0] * p["prompt"] + tokens[1] * p["completion"] + busquedas * p["web_search"]


def estimar(cat: dict[str, dict], instancias: int, reps: int) -> dict[str, float]:
    por_motor = {}
    for motor, rol in MOTORES.items():
        # búsqueda configurada por motor (Ajustes · ENGINE_SEARCH_*); Perplexity busca por sí mismo
        from geo import search_config as sc
        from geo.settings import get as ajuste

        precio_nativo = cat[ROLES[rol]]["web_search"]
        if motor == "Perplexity":
            tok, busq = TOK_MOTOR_NATIVO, precio_nativo
        else:
            b = sc.parse(ajuste(f"ENGINE_SEARCH_{motor.upper()}"))
            tok, busq = (sc.tokens_entrada_estimados(b), TOK_SALIDA_MOTOR), sc.precio_busqueda_usd(b, precio_nativo)
        por_motor[motor] = (coste(cat, rol, tok) + busq) * instancias * reps
    consultas = instancias * reps * len(MOTORES)
    juez = coste(cat, "LLM_MODEL", TOK_JUEZ) * consultas  # como máximo, una llamada por respuesta
    # tokens de cada llamada × nº de llamadas, más las búsquedas web de ese paso (cada una al precio del catálogo)
    fijos = sum(coste(cat, rol, tok) * n + bus * cat[ROLES[rol]]["web_search"] for _, rol, n, tok, bus in FIJOS)
    return {"consultas": consultas, **{f"motor:{k}": v for k, v in por_motor.items()}, "juez": juez, "fijos": fijos, "total_usd": sum(por_motor.values()) + juez + fijos}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--online", action="store_true", help="descarga y guarda antes el catálogo público (sin clave ni gasto)")
    ap.add_argument("--instancias-p1", type=int, default=38, help="instancias de prioridad P1 del banco (tamaño Rápido)")
    ap.add_argument("--instancias", type=int, default=52, help="instancias totales del banco (Estándar y Completo)")
    ap.add_argument("--usd-eur", type=float, default=0.92)
    a = ap.parse_args()
    cat = cargar_catalogo(a.online)
    faltan = [m for m in ROLES.values() if m not in cat]
    if faltan:
        sys.exit(f"Faltan en el catálogo guardado: {', '.join(faltan)}. Ejecuta con --online.")

    casos = [("Mínimo de Fase 6 (3 instancias, 1 rep.)", 3, 1), ("Rápido (P1, 2 rep.)", a.instancias_p1, 2),
             ("Estándar (todo, 2 rep.)", a.instancias, 2), ("Completo (todo, 3 rep.)", a.instancias, 3)]
    print("Reparto por rol:")
    for rol, modelo in ROLES.items():
        p = cat[modelo]
        print(f"  {rol:<26} {modelo:<30} entrada {p['prompt'] * 1e6:5.2f} $/M · salida {p['completion'] * 1e6:5.2f} $/M · búsqueda {p['web_search']:.3f} $")
    print()
    print(f"{'Tamaño':<42}{'Consultas':>10}{'Motores $':>11}{'Juez $':>9}{'Fijos $':>9}{'Total $':>9}{'Total €':>9}")
    for nombre, inst, reps in casos:
        r = estimar(cat, inst, reps)
        motores = sum(v for k, v in r.items() if k.startswith("motor:"))
        print(f"{nombre:<42}{int(r['consultas']):>10}{motores:>11.2f}{r['juez']:>9.2f}{r['fijos']:>9.2f}{r['total_usd']:>9.2f}{r['total_usd'] * a.usd_eur:>9.2f}")


if __name__ == "__main__":
    main()
