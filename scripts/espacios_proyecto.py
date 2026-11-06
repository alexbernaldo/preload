"""Pone espacio no separable entre cifra y «%» o «€» en los textos ya guardados de un proyecto (sin llamadas al LLM).

    python scripts/espacios_proyecto.py <carpeta_del_proyecto>

Los textos nuevos ya salen así (geo.text.formato_es); esto actualiza los de proyectos anteriores: hallazgos, mercado, plan y propuesta.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

PATRON = re.compile(r"(?<=\d) (?=[%€])")


def limpiar(obj):
    if isinstance(obj, str):
        return PATRON.sub("\u00a0", obj)
    if isinstance(obj, list):
        return [limpiar(x) for x in obj]
    if isinstance(obj, dict):
        return {k: limpiar(v) for k, v in obj.items()}
    return obj


if __name__ == "__main__":
    run = Path(sys.argv[1]) / "run"
    for nombre in ("findings.json", "market.json", "plan.json", "propuesta.json", "revision.json"):
        f = run / nombre
        if f.exists():
            datos = json.loads(f.read_text(encoding="utf-8"))
            nuevo = limpiar(datos)
            if nuevo != datos:
                f.write_text(json.dumps(nuevo, ensure_ascii=False, indent=2), encoding="utf-8")
                print("actualizado:", nombre)
