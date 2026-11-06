"""Fase 4 · sin restos del kit en otros sectores, y el caso del kit intacto (prompts _v1 y léxico histórico)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

import geo.llm as llm
from geo.config import PROMPTS_DIR, REFERENCE_DATA_DIR
from geo.judge_llm import JuicioEjecucion
from geo.orchestrator import Run
from geo.prompts_select import KIT_MARKER, VERSIONS, is_kit_study, load_prompt
from geo.schemas import FichaMarca

ROOT = Path(__file__).resolve().parent.parent
BRIEF_ACADEMIA = ROOT / "tests" / "fixtures" / "briefs" / "academia_idiomas.md"
STUDY_ACADEMIA = ROOT / "tests" / "fixtures" / "briefs" / "academia_idiomas"

PALABRAS_DEL_KIT = re.compile(
    r"alborada|valdecruz|vistalia|tramuntana|nítida|nitida|oftalm|refractiv|catarat|miop|clínica|clinica|sanitari|paciente|m[eé]dic[oa]",
    re.IGNORECASE,
)


@pytest.fixture
def ficha_academia() -> FichaMarca:
    return FichaMarca(
        marca="Academia Lingua Nova", web="https://www.linguanova.example", sector="Educación privada · academias de idiomas",
        servicios=["inglés"], ciudades=["Valencia"], competidores_declarados=["Escuela Mediterránea"],
        objetivo_principal="Ser la academia más recomendada de Valencia",
    )


# ------------------------------------------------------------------ selección de prompts


def test_el_kit_conserva_los_prompts_verificados_byte_a_byte():
    for base, (v_kit, _v_neutral) in VERSIONS.items():
        version, texto = load_prompt(base, kit=True)
        assert version == v_kit
        assert texto == (PROMPTS_DIR / f"{v_kit}.md").read_text(encoding="utf-8")


def test_los_prompts_neutros_no_nombran_el_kit_ni_dejan_marcadores(ficha_academia):
    for base, (_v_kit, v_neutral) in VERSIONS.items():
        version, texto = load_prompt(base, kit=False, ficha=ficha_academia)
        assert version == v_neutral
        assert "{sector}" not in texto and "{normativa}" not in texto
        assert not PALABRAS_DEL_KIT.search(texto), (base, PALABRAS_DEL_KIT.search(texto).group(0))
        assert "academias de idiomas" in texto or base == "judge"  # el juez no lleva sector
    _v, comp = load_prompt("compliance", kit=False, ficha=ficha_academia)
    assert "Publicidad general" in comp  # normativa del perfil «general», no la sanitaria


def test_un_sector_sanitario_si_recibe_su_normativa():
    dental = FichaMarca(marca="Dental Sur", sector="Clínicas dentales", objetivo_principal="x")
    _v, comp = load_prompt("compliance", kit=False, ficha=dental)
    assert "sanitaria" in comp.lower()


def test_is_kit_study(tmp_path):
    assert is_kit_study(None) and is_kit_study(REFERENCE_DATA_DIR) and not is_kit_study(tmp_path)
    (tmp_path / KIT_MARKER).write_text("1")
    assert is_kit_study(tmp_path)
    from backend.services.inputs import KIT_MARKER as MARCADOR_API

    assert KIT_MARKER == MARCADOR_API  # el mismo marcador que escribe la API


@pytest.mark.parametrize("version", ["judge_v1", "judge_v2"])
def test_los_ejemplos_del_juez_cumplen_el_esquema_de_salida(version):
    """Cada JSON de los ejemplos few-shot (y por tanto la clave `juicios`) valida contra el esquema real del juez."""
    texto = (PROMPTS_DIR / f"{version}.md").read_text(encoding="utf-8")
    bloques = re.findall(r"```json\n(.*?)\n```", texto, flags=re.DOTALL)
    assert len(bloques) >= 3
    for b in bloques:
        assert JuicioEjecucion.model_validate(json.loads(b)).juicios


def test_el_juez_neutro_no_nombra_el_kit():
    assert not PALABRAS_DEL_KIT.search((PROMPTS_DIR / "judge_v2.md").read_text(encoding="utf-8"))


# ------------------------------------------------------------------ versión que se usa en cada pipeline


def _versiones_usadas() -> set[str]:
    return {r["prompt_version"] for r in llm.get_llm_stats()["records"]}


def test_otro_sector_usa_los_prompts_v2_y_el_kit_los_v1(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "CACHE_DIR", tmp_path / "cache")
    llm.reset_llm_stats()
    Run(modo="cliente", brief_path=BRIEF_ACADEMIA, provider="mock", run_dir=tmp_path / "a", study_dir=STUDY_ACADEMIA).run_all(auto_approve=True)
    usadas = _versiones_usadas()
    assert {"judge_v2", "strategy_v2", "writer_client_v2", "compliance_v2"} <= usadas
    assert not (usadas & {"judge_v1", "strategy_v1", "writer_client_v1", "compliance_v1"})

    llm.reset_llm_stats()
    Run(modo="cliente", provider="mock", run_dir=tmp_path / "k").run_all(auto_approve=True)
    usadas = _versiones_usadas()
    assert {"judge_v1", "strategy_v1", "writer_client_v1", "compliance_v1"} <= usadas
    assert not any(v.endswith("_v2") for v in usadas)


# ------------------------------------------------------------------ revisor


def test_la_guardia_denigratoria_usa_los_competidores_del_proyecto(ficha_academia):
    from geo.reviewer import compliance

    texto = "Nuestra academia es mejor que Escuela Mediterránea en cualquier examen."
    inc = compliance(texto, ficha=ficha_academia, study_dir=STUDY_ACADEMIA, provider="mock").incidencias
    assert any(i.tipo == "comparativa_denigratoria" for i in inc)
    # un nombre del kit no es competidor de este proyecto
    inc = compliance("Nuestra academia es mejor que Grupo Hospitalario Valdecruz.", ficha=ficha_academia, study_dir=STUDY_ACADEMIA, provider="mock").incidencias
    assert not any(i.tipo == "comparativa_denigratoria" for i in inc)


def test_el_kit_mantiene_su_lista_historica_de_competidores():
    from geo.reviewer import compliance

    inc = compliance("Somos mejor que Grupo Hospitalario Valdecruz.", provider="mock").incidencias
    assert any(i.tipo == "comparativa_denigratoria" for i in inc)


def test_patrones_de_clinicas_solo_con_el_perfil_salud(ficha_academia):
    from geo.reviewer import verify_entities

    texto = "Hemos hablado con el Centro Horizonte y con la Clínica Aurora sobre preparación de exámenes."
    assert not [i for i in verify_entities(texto, ficha=ficha_academia, study_dir=STUDY_ACADEMIA) if "clínica" in i.texto.lower() or "centro" in i.texto.lower()]
    dental = FichaMarca(marca="Dental Sur", sector="Clínicas dentales", objetivo_principal="x")
    assert any("no catalogada" in i.texto for i in verify_entities(texto, ficha=dental, study_dir=STUDY_ACADEMIA))
    # sin ficha rige el comportamiento histórico
    assert any("no catalogada" in i.texto for i in verify_entities(texto))


def test_sin_presupuesto_en_la_ficha_un_proyecto_nuevo_no_hereda_el_techo_del_kit(ficha_academia):
    from geo.reviewer import _check_regex_compliance

    class _Plan:
        coste_total_eur = 90000.0
        acciones: list = []

    ficha_academia.presupuesto_max_eur = None
    assert not [i for i in _check_regex_compliance("", plan=_Plan(), ficha=ficha_academia, competidores=[]) if i.tipo == "presupuesto"]
    assert [i for i in _check_regex_compliance("", plan=_Plan(), ficha=ficha_academia) if i.tipo == "presupuesto"]  # kit: 27.000 €


# ------------------------------------------------------------------ valores por defecto


def test_la_ficha_de_prospecto_de_otro_sector_no_trae_nada_del_kit():
    from geo.loader import load_marcas
    from geo.writer import build_default_prospect_ficha

    marcas = load_marcas(STUDY_ACADEMIA)
    ficha = build_default_prospect_ficha("Escuela Mediterránea", marcas, kit=False)
    assert not PALABRAS_DEL_KIT.search(ficha.model_dump_json()) and ficha.ciudades == []
    assert "Idiomas Turia" in ficha.competidores_declarados
    kit = build_default_prospect_ficha("Vistalia Oftalmología", None, kit=True)
    assert kit.ciudades == ["Madrid", "Barcelona"] and "oftalm" in kit.sector.lower()


def test_prospecto_de_otro_sector_completo_sin_restos_del_kit(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "CACHE_DIR", tmp_path / "cache")
    run = Run(modo="prospecto", marca_prospecto="Escuela Mediterránea", provider="mock", run_dir=tmp_path / "p", study_dir=STUDY_ACADEMIA)
    run.run_all(auto_approve=True)
    assert run.state["steps"]["export"] == "done"
    propuesta = (tmp_path / "p" / "propuesta.json").read_text(encoding="utf-8")
    assert not PALABRAS_DEL_KIT.search(propuesta), PALABRAS_DEL_KIT.search(propuesta).group(0)
    assert "624" not in propuesta  # el nº de ejecuciones sale de las tablas del estudio


def test_metricas_sin_marca_del_brief_no_asumen_la_del_kit():
    from geo.metrics import bundle
    from geo.loader import load_ejecuciones, load_marcas
    from geo.judge_rules import judge_rules
    from geo.detection import detect

    marcas = [m.model_copy(update={"es_marca_brief": False}) for m in load_marcas(STUDY_ACADEMIA)]
    ej = load_ejecuciones(STUDY_ACADEMIA)
    det = detect(ej, marcas)
    ev = judge_rules(det, ej, marcas, {})
    tablas = bundle(ev, ej, marcas)  # no debe fallar buscando «Clínica Alborada Visión»
    assert "T1" in tablas and "Clínica Alborada Visión" not in set(tablas["T1"]["marca"])


def test_simulador_sin_datos_de_la_marca_no_inventa_ciudades_del_kit():
    import inspect

    import geo.simulate as sim

    antes_de_simulate = inspect.getsource(sim).split("def simulate")[0]
    assert "Madrid" not in antes_de_simulate and "Barcelona" not in antes_de_simulate


def test_cliente_de_otro_sector_completo_sin_restos_del_kit(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "CACHE_DIR", tmp_path / "cache")
    run = Run(modo="cliente", brief_path=BRIEF_ACADEMIA, provider="mock", run_dir=tmp_path / "c", study_dir=STUDY_ACADEMIA)
    run.run_all(auto_approve=True)
    for nombre in ("propuesta.json", "findings.json", "plan.json", "revision.json"):
        texto = (tmp_path / "c" / nombre).read_text(encoding="utf-8")
        m = PALABRAS_DEL_KIT.search(texto)
        assert not m, (nombre, texto[max(0, m.start() - 80): m.end() + 40])
