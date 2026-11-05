"""Fase 4B · arreglos de la comprobación visual (parser de ciudades, sector, mercado, formato es-ES, anexo de evidencias)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

import geo.llm as llm
from geo.config import REFERENCE_DATA_DIR
from geo.intake import parse_template
from geo.orchestrator import Run
from geo.schemas import FichaMarca

ROOT = Path(__file__).resolve().parent.parent
BRIEF_ACADEMIA = ROOT / "tests" / "fixtures" / "briefs" / "academia_idiomas.md"
STUDY_ACADEMIA = ROOT / "tests" / "fixtures" / "briefs" / "academia_idiomas"
BRIEF_KIT = REFERENCE_DATA_DIR / "Brief_de_ejemplo_Clinica_Alborada.md"


def _brief_lingua() -> str:
    src = (ROOT / "tests" / "api" / "brief_lingua.py").read_text(encoding="utf-8")
    i = src.index('BRIEF = """') + 11
    return src[i: src.index('"""', i)]


# ------------------------------------------------------------------ ciudades y sector


def test_el_parser_extrae_todas_las_sedes_del_brief():
    f = parse_template(_brief_lingua())
    assert f.ciudades == ["Valencia", "Alicante"] and f.ciudad_principal == "Valencia" and f.ciudad_crecimiento == "Alicante"
    f = parse_template(BRIEF_ACADEMIA.read_text(encoding="utf-8"))
    assert f.ciudades == ["Valencia", "Castellón"] and f.ciudad_crecimiento == "Castellón"


def test_el_parser_no_cambia_las_ciudades_del_kit():
    f = parse_template(BRIEF_KIT.read_text(encoding="utf-8"))
    assert f.ciudades == ["Madrid", "Barcelona"] and (f.ciudad_principal, f.ciudad_crecimiento) == ("Madrid", "Barcelona")


@pytest.mark.parametrize("texto,esperado", [
    ("2 centros en Valencia y 1 centro en Alicante", ["Valencia", "Alicante"]),
    ("Gijón: queremos consolidar el centro abierto en 2024", ["Gijón"]),
    ("Sede central en Santiago de Compostela (abierta en 2019)", ["Santiago de Compostela"]),
    ("Presencia en España y en Europa", []),
    ("", []),
])
def test_toponimos_del_texto(texto, esperado):
    from geo.intake import _ciudades_del_texto

    assert _ciudades_del_texto(texto) == esperado


def test_el_sector_se_usa_con_la_granularidad_del_brief():
    from geo.sectors import sector_granular
    from geo.study.prompt_bank import mock_proposal

    f = parse_template(_brief_lingua())
    assert (f.sector, sector_granular(f)) == ("Educación", "academias de idiomas")
    textos = " ".join(p.plantilla for p in mock_proposal(f).plantillas)
    assert "academias de idiomas" in textos and "educación" not in textos.lower()
    assert sector_granular(FichaMarca(marca="X", sector="Clínicas (oftalmología)", objetivo_principal="y")) == "clínicas"


def test_el_revisor_acepta_las_ciudades_de_la_ficha_y_etiqueta_bien_las_que_no():
    from geo.reviewer import compliance, verify_entities

    f = parse_template(_brief_lingua())
    assert not [i for i in verify_entities("Reforzaremos el centro de Alicante.", ficha=f, study_dir=STUDY_ACADEMIA) if "alicante" in i.texto.lower()]
    inc = [i for i in verify_entities("También abriremos en Zaragoza.", ficha=f, study_dir=STUDY_ACADEMIA) if "zaragoza" in i.texto.lower()]
    assert inc and inc[0].tipo == "entidad_no_catalogada" and "entidad" in inc[0].tipo  # el sello cuenta «entidad»
    assert not any(i.tipo == "cifra_no_trazable" for i in compliance("También abriremos en Zaragoza.", ficha=f, study_dir=STUDY_ACADEMIA, provider="mock").incidencias)


# ------------------------------------------------------------------ mercado y formato


def _run(tmp_path, monkeypatch, nombre, **kw):
    monkeypatch.setattr(llm, "CACHE_DIR", tmp_path / "cache")
    llm.reset_llm_stats()
    run = Run(provider="mock", run_dir=tmp_path / nombre, **kw)
    run.run_all(auto_approve=True)
    return run


def test_el_mercado_de_otro_sector_no_menciona_competidores_del_kit(tmp_path, monkeypatch):
    run = _run(tmp_path, monkeypatch, "a", modo="cliente", brief_path=BRIEF_ACADEMIA, study_dir=STUDY_ACADEMIA)
    discrepancias = " ".join(run.load_market().discrepancias_brief)
    assert "Tramuntana" not in discrepancias and "referencia premium" not in discrepancias
    assert "líder real" in discrepancias and "competidor declarado en el brief" in discrepancias


def test_el_mercado_del_kit_conserva_su_texto(tmp_path, monkeypatch):
    run = _run(tmp_path, monkeypatch, "k", modo="cliente")
    assert "referencia premium declarada Instituto Oftálmico Tramuntana" in " ".join(run.load_market().discrepancias_brief)


@pytest.mark.parametrize("otro_sector", [True, False])
def test_los_textos_generados_salen_en_es_es(tmp_path, monkeypatch, otro_sector):
    kw = dict(brief_path=BRIEF_ACADEMIA, study_dir=STUDY_ACADEMIA) if otro_sector else {}
    run = _run(tmp_path, monkeypatch, "f", modo="cliente", **kw)
    textos = [h.descripcion for h in run.load_hallazgos()] + [h.titulo for h in run.load_hallazgos()]
    textos += run.load_market().discrepancias_brief + [m.nota for m in run.load_market().marcas]
    for t in textos:
        assert not re.search(r"(?<![\w.,])\d+\.\d+[\s ]?%", t), t  # nada de «10.0%»
    assert any(re.search(r"\d+,\d[  ]%", t) for t in textos)  # con espacio no separable fuera del kit


# ------------------------------------------------------------------ anexo de evidencias


@pytest.mark.parametrize("otro_sector", [True, False])
def test_las_evidencias_tecnicas_van_al_anexo(tmp_path, monkeypatch, otro_sector):
    kw = dict(brief_path=BRIEF_ACADEMIA, study_dir=STUDY_ACADEMIA) if otro_sector else {}
    run = _run(tmp_path, monkeypatch, "e", modo="cliente", **kw)
    secciones = run.load_propuesta().secciones
    titulos = list(secciones)
    assert titulos[-1].startswith("Anexo A") and len(titulos) == 11
    cuerpo = secciones["5. Hallazgos clave"]
    assert not re.search(r"EJ-\d+|`tasa_|`score_|`pct_", cuerpo)  # sin identificadores internos ni nombres de métrica
    assert "Anexo A" in cuerpo
    anexo = secciones[titulos[-1]]
    assert re.search(r"EJ-\d+", anexo) and "respuestas de apoyo" in anexo
    assert run.load_propuesta().revision.cifras_no_trazables == 0


# ------------------------------------------------------------------ plan por sector


def test_los_responsables_dependen_del_perfil():
    from geo.sectors import select_profile

    academia = select_profile(parse_template(_brief_lingua()))["responsables"]
    kit = select_profile(parse_template(BRIEF_KIT.read_text(encoding="utf-8")))["responsables"]
    assert "cliente_medico" not in academia and "cliente_medico" in kit
