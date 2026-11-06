"""Un estudio solo con prompts espontáneos (sin marca ni par) no rompe las métricas: la tabla de reputación asistida queda vacía."""

from __future__ import annotations

from pathlib import Path

from geo.detection import detect
from geo.judge_rules import judge_rules
from geo.loader import load_ejecuciones, load_marcas
from geo.metrics import bundle

STUDY = Path(__file__).resolve().parent / "fixtures" / "briefs" / "academia_idiomas"


def test_las_metricas_sin_prompts_asistidos_no_fallan():
    ej = load_ejecuciones(STUDY)
    ej = ej[ej["espontanea"] == True].copy()  # noqa: E712
    assert len(ej) > 0
    marcas = load_marcas(STUDY)
    tablas = bundle(judge_rules(detect(ej, marcas), ej, marcas, {}), ej, marcas)
    assert "T9" in tablas and tablas["T9"].empty and "fuerza_media" in tablas["T9"].columns


def test_los_hallazgos_sin_prompts_asistidos_no_fallan():
    from geo.findings import generate_findings
    from geo.schemas import FichaMarca

    ej = load_ejecuciones(STUDY)
    ej = ej[ej["espontanea"] == True].copy()  # noqa: E712
    marcas = load_marcas(STUDY)
    tablas = bundle(judge_rules(detect(ej, marcas), ej, marcas, {}), ej, marcas)
    ficha = FichaMarca(marca=next(m.nombre for m in marcas if m.es_marca_brief), sector="Educación", objetivo_principal="Ser la academia más recomendada de Valencia")
    assert isinstance(generate_findings(tablas, ficha), list)


def test_hallazgos_cuando_ningun_asistente_nombra_ninguna_marca():
    from geo.findings import generate_findings
    from geo.schemas import FichaMarca

    ej = load_ejecuciones(STUDY)
    ej = ej[ej["espontanea"] == True].copy()  # noqa: E712
    ej["respuesta"] = "No puedo recomendar una academia concreta sin más datos."
    marcas = load_marcas(STUDY)
    tablas = bundle(judge_rules(detect(ej, marcas), ej, marcas, {}), ej, marcas)
    for t in ("T6", "T7", "T8", "T9"):
        assert tablas[t].empty and len(tablas[t].columns) > 0, t
    ficha = FichaMarca(marca=next(m.nombre for m in marcas if m.es_marca_brief), sector="Educación", objetivo_principal="x")
    assert isinstance(generate_findings(tablas, ficha), list)
