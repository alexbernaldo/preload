"""Selección de prompts: el caso del kit conserva los verificados (`_v1`); cualquier otro sector usa los neutros (`_v2`).

Los `_v2` no nombran ningún sector ni normativa: llevan los marcadores `{sector}` y `{normativa}`, que se rellenan con
la ficha y el perfil de sector del proyecto (`geo/sectors.py`).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from geo.config import PROMPTS_DIR, REFERENCE_DATA_DIR

KIT_MARKER = ".kit"  # el mismo marcador que escribe la API cuando un proyecto usa los datos del kit

# prompt -> (versión del kit, versión neutra)
VERSIONS: dict[str, tuple[str, str]] = {
    "judge": ("judge_v1", "judge_v2"),
    "compliance": ("compliance_v1", "compliance_v2"),
    "strategy": ("strategy_v1", "strategy_v2"),
    "writer_client": ("writer_client_v1", "writer_client_v2"),
    "writer_prospect": ("writer_prospect_v1", "writer_prospect_v2"),
}


def is_kit_study(study_dir: Path | str | None) -> bool:
    """`True` si el estudio es el del kit (carpeta de referencia, marcador del proyecto o sin carpeta indicada)."""
    if study_dir is None:
        return True
    d = Path(study_dir)
    return d.resolve() == REFERENCE_DATA_DIR.resolve() or (d / KIT_MARKER).exists()


def render(text: str, ficha: Any = None) -> str:
    """Rellena `{sector}` y `{normativa}` con la ficha y el perfil de sector; sin ficha deja textos genéricos."""
    from geo.sectors import select_profile

    sector = (getattr(ficha, "sector", "") or "").strip() or "el sector del cliente"
    normativa = ((select_profile(ficha).get("normativa") or {}).get("descripcion") or "").strip()
    normativa = " ".join(normativa.split()) or "Publicidad general: sin promesas de resultados ni comparativas denigratorias."
    return text.replace("{sector}", sector).replace("{normativa}", normativa)


def load_prompt(base: str, *, kit: bool, ficha: Any = None) -> tuple[str, str]:
    """Devuelve `(prompt_version, texto)` del prompt `base` para el kit (tal cual) o para otro sector (parametrizado)."""
    v_kit, v_neutral = VERSIONS[base]
    version = v_kit if kit else v_neutral
    text = (PROMPTS_DIR / f"{version}.md").read_text(encoding="utf-8")
    return version, text if kit else render(text, ficha)
