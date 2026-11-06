"""Cuando ninguna marca aparece (no hay líder), revisor sin falsos positivos, cifras sin Markdown y sector con la granularidad del brief."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

import geo.llm as llm
from geo.detection import detect
from geo.discovery import descubrir
from geo.findings import generate_findings
from geo.intake import separar_sector
from geo.judge_rules import judge_rules
from geo.loader import load_ejecuciones, load_marcas
from geo.metrics import bundle
from geo.orchestrator import Run
from geo.reviewer import compliance, verify_entities
from geo.schemas import FichaMarca
from geo.text import quitar_negrita_en_cifras

sys.path.insert(0, str(Path(__file__).resolve().parent / "api"))
from brief_lingua import BRIEF  # noqa: E402

REAL = Path(__file__).resolve().parent / "fixtures" / "estudio_sin_apariciones"  # respuestas reales de un estudio de la fase 6


@pytest.fixture(scope="module")
def datos():
    ej, marcas = load_ejecuciones(REAL), load_marcas(REAL)
    tablas = bundle(judge_rules(detect(ej, marcas), ej, marcas, {}), ej, marcas)
    ficha = FichaMarca(marca=next(m.nombre for m in marcas if m.es_marca_brief), sector="Educación", subsector="academias de idiomas",
                       objetivo_principal="Ser la academia más recomendada")
    return ej, marcas, tablas, ficha


def test_hallazgos_sin_apariciones_no_nombran_lider_y_traen_la_competencia_fuera_del_radar(datos):
    ej, marcas, tablas, ficha = datos
    h = generate_findings(tablas, ficha, descubiertas=descubrir(ej, marcas))
    assert [x.id for x in h] == ["H1", "H2"]
    assert h[0].titulo == "Ninguna de las marcas monitorizadas aparece en las respuestas de los asistentes"
    assert h[0].evidencias[0].valor == 0.0 and h[0].evidencias[0].ejecucion_ids  # la evidencia son respuestas reales
    assert "competidores fuera del radar" in h[1].titulo and h[1].tipo == "competencia"
    assert h[1].evidencias[0].tabla == "T13" and h[1].evidencias[0].ejecucion_ids
    assert not any("líder" in x.descripcion and "0,0" in x.descripcion and "no hay" not in x.descripcion for x in h)


def test_sin_descubiertas_solo_queda_el_hallazgo_de_invisibilidad(datos):
    _, _, tablas, ficha = datos
    assert [x.titulo for x in generate_findings(tablas, ficha)] == ["Ninguna de las marcas monitorizadas aparece en las respuestas de los asistentes"]


def test_el_resumen_de_metricas_marca_que_no_hay_lider(datos):
    _, _, tablas, _ = datos
    import json
    import tempfile

    from geo.metrics import bundle as _b  # noqa: F401  (el resumen se escribe con persist_dir)

    ej, marcas = load_ejecuciones(REAL), load_marcas(REAL)
    with tempfile.TemporaryDirectory() as d:
        _b(judge_rules(detect(ej, marcas), ej, marcas, {}), ej, marcas, persist_dir=Path(d))
        resumen = json.loads((Path(d) / "metrics.json").read_text(encoding="utf-8"))
    assert resumen["sin_apariciones"] is True and resumen["lider_espontaneo"] == ""


def test_palabras_corrientes_no_son_entidades(datos):
    _, _, _, ficha = datos
    texto = "Conviene compararse con el mercado y revisar las opciones comparables; guiar al alumno ayuda a decidir."
    assert not [i for i in verify_entities(texto, ficha=ficha, study_dir=REAL) if "compar" in i.texto or "guia" in i.texto]
    # un medio inventado sigue detectándose
    assert any("comparaacademias" in i.texto for i in verify_entities("Según comparaacademias, hay dudas.", ficha=ficha, study_dir=REAL))


def test_un_lider_con_cero_por_ciento_es_una_incidencia_y_un_lider_real_no(datos):
    _, _, _, ficha = datos
    mal = compliance("Frente al líder Academia Lingua Turia (0,0 % de aparición) hay mucho margen.", ficha=ficha, study_dir=REAL, provider="mock")
    assert any(i.tipo == "cifra_no_trazable" and "líder" in i.texto.lower() and i.bloqueante for i in mal.incidencias)
    bien = compliance("Frente al líder Escuela Babel (40,0 % de aparición) hay mucho margen.", ficha=ficha, study_dir=REAL, provider="mock")
    assert not any(i.tipo == "cifra_no_trazable" and "líder" in i.texto.lower() for i in bien.incidencias)


def test_las_cifras_salen_sin_asteriscos():
    assert quitar_negrita_en_cifras("La inversión es **11.050 €**, un **12,5 %** y **A1** o **Texto**.") == "La inversión es 11.050 €, un 12,5 % y **A1** o **Texto**."


def test_una_accion_de_plan_no_es_una_promesa_aunque_el_llm_la_marque(datos, monkeypatch):
    from geo import reviewer
    from geo.schemas import Incidencia

    _, _, _, ficha = datos

    class _Salida:
        incidencias = [
            Incidencia(tipo="promesa_resultado", texto="Asegurar que los bots de IA rastreen la web sin fricción", sugerencia="x", bloqueante=True),
            Incidencia(tipo="promesa_resultado", texto="Garantizamos el primer puesto en seis meses", sugerencia="x", bloqueante=True),
        ]

    monkeypatch.setattr(reviewer, "complete_json", lambda **kw: _Salida())
    inc = reviewer.compliance("Texto sin más.", ficha=ficha, study_dir=REAL, provider="mock").incidencias
    textos = [i.texto for i in inc if i.tipo == "promesa_resultado"]
    assert textos == ["Garantizamos el primer puesto en seis meses"]


def test_sector_y_subsector_se_separan_tambien_cuando_rellena_el_llm(monkeypatch):
    from geo import intake

    assert separar_sector("Educación · academias de idiomas") == ("Educación", "academias de idiomas")
    assert separar_sector("Sanidad privada") == ("Sanidad privada", None)
    llm_ficha = FichaMarca(marca="Academia Lingua Turia", sector="Educación - academias de idiomas", objetivo_principal="x")
    monkeypatch.setattr(intake, "complete_json", lambda **kw: llm_ficha)
    ficha = intake.extract_llm(BRIEF, provider="mock")
    assert (ficha.sector, ficha.subsector) == ("Educación", "academias de idiomas")


def test_pipeline_completo_sin_apariciones(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "CACHE_DIR", tmp_path / "cache")
    brief = tmp_path / "brief.md"
    brief.write_text(BRIEF, encoding="utf-8")
    run = Run(modo="cliente", brief_path=brief, provider="mock", run_dir=tmp_path / "run", study_dir=REAL)
    run.run_all(auto_approve=True)
    assert run.state["steps"]["export"] == "done"
    import json

    h = json.loads((tmp_path / "run" / "findings.json").read_text(encoding="utf-8"))
    assert h[0]["titulo"].startswith("Ninguna de las marcas monitorizadas aparece")
    texto = (tmp_path / "run" / "propuesta.json").read_text(encoding="utf-8")
    assert "líder Academia" not in texto


# ---------------------------------------------------------------- redondeo unificado y selección de hallazgos del prospecto


def test_redondeo_mitad_arriba_como_la_interfaz():
    from geo.text import redondear, redondeo_historico

    assert redondear(21.25, 1) == 21.3 and redondear(17 / 80 * 100, 1) == 21.3 and redondear(21.249999999999996, 1) == 21.3
    assert redondear(2.675, 2) == 2.68 and redondear(-1.25, 1) == -1.3 and redondear(40.5) == 41
    redondeo_historico(True)  # el kit conserva el round de Python (mitad al par): sus textos están verificados
    try:
        assert redondear(21.25, 1) == 21.2 and redondear(41.25, 1) == 41.2
    finally:
        redondeo_historico(False)


def test_el_verificador_acepta_el_redondeo_antiguo_y_el_nuevo():
    from geo.reviewer import verify_numbers

    ctx = {"metrics": {"tasa_aparicion_espontanea": 0.2125}}
    for texto in ("Aparece en el 21,2 % de las consultas.", "Aparece en el 21,3 % de las consultas."):
        incidencias, verificadas, no_trazables = verify_numbers(texto, ctx)
        assert no_trazables == 0 and verificadas >= 1, texto


def _hallazgo(id_, metrica, tipo="motor"):
    from geo.schemas import Evidencia, Hallazgo

    return Hallazgo(id=id_, titulo=f"t{id_}", descripcion="d", tipo=tipo, evidencias=[Evidencia(metrica=metrica, valor=1.0, n=10, tabla="T1", ejecucion_ids=["EJ-0001"])],
                    impacto="alto", confianza="alta", prioridad=int(id_[1:]))


def test_el_prospecto_elige_contraste_competidores_fuera_del_radar_y_el_mas_fuerte_del_resto():
    from geo.writer import seleccionar_hallazgos_prospecto

    hs = [_hallazgo("H1", "tasa[motor=Claude]"), _hallazgo("H2", "score[brecha]"), _hallazgo("H3", "x"), _hallazgo("H4", "contraste_asistida_espontanea.score_asistido[marca=X]", "reputacion"),
          _hallazgo("H5", "marcas_fuera_del_radar[marca=Y]", "competencia")]
    sel = seleccionar_hallazgos_prospecto(hs)
    assert [h.id for h in sel] == ["H1", "H2", "H3"]
    assert [h.titulo for h in sel] == ["tH4", "tH5", "tH1"]  # contraste, fuera del radar y el más fuerte del resto, renumerados
    sin = seleccionar_hallazgos_prospecto(hs[:3])  # si no existen, por prioridad
    assert [h.titulo for h in sin] == ["tH1", "tH2", "tH3"]


def test_las_instituciones_publicas_son_alternativas_y_no_competidores(datos):
    from geo.findings import es_institucion_publica

    assert es_institucion_publica("Escuela Oficial de Idiomas") and es_institucion_publica("Universidad de Alcalá")
    assert not es_institucion_publica("What's Up!") and not es_institucion_publica("British Council")
    ej, marcas, tablas, ficha = datos
    desc = [{"nombre": "What's Up!", "apariciones": 21, "motores": ["ChatGPT"], "dominio": "", "evidencia_ids": ["EJ-0001"]},
            {"nombre": "Escuela Oficial de Idiomas", "apariciones": 19, "motores": ["ChatGPT"], "dominio": "", "evidencia_ids": ["EJ-0002"]},
            {"nombre": "My English School", "apariciones": 12, "motores": ["ChatGPT"], "dominio": "", "evidencia_ids": ["EJ-0003"]},
            {"nombre": "Cambly", "apariciones": 5, "motores": ["ChatGPT"], "dominio": "", "evidencia_ids": ["EJ-0004"]}]
    h = next(x for x in generate_findings(tablas, ficha, descubiertas=desc) if "fuera del radar" in x.titulo)
    assert "3 competidores fuera del radar" in h.titulo  # sin la escuela oficial
    assert "What's Up! (21), My English School (12), Cambly (5)" in h.descripcion
    assert "alternativas públicas Escuela Oficial de Idiomas (19)" in h.descripcion


def test_los_textos_de_discrepancias_usan_el_mismo_redondeo_que_la_tabla(datos):
    """17/80 = 21,25 %: el texto dice 21,3 % (igual que la interfaz), no 21,2 %, fuera del kit."""
    import re

    from geo.market import build_market

    ej, marcas, tablas, ficha = datos
    texto = " ".join(build_market(ficha, marcas, tablas, ej).discrepancias_brief)
    t1 = tablas["T1_espontanea"]
    for _, fila in t1.iterrows():
        pct = float(fila["tasa_aparicion"]) * 100.0
        if abs(pct * 10 - round(pct * 10)) > 1e-9 and abs((pct * 10) % 1 - 0.5) < 1e-6:  # empate exacto en el segundo decimal
            esperado = f"{pct + 1e-9:.1f}".replace(".", ",")
            assert re.search(rf"{esperado} ?%", texto) or fila["marca"] not in texto
