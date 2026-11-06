"""Preguntas con ciudad para negocios locales y filtro con el modelo de las marcas descubiertas."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

import geo.llm as llm
from geo import discovery
from geo.discovery import _Filtrado, _MarcaFiltrada, descubrir, descubrir_filtrado
from geo.loader import load_ejecuciones, load_marcas
from geo.schemas import FichaMarca
from geo.study import prompt_bank as pb

REAL = Path(__file__).resolve().parent / "fixtures" / "estudio_sin_apariciones"


def _ficha(ciudades: list[str]) -> FichaMarca:
    return FichaMarca(marca="Academia Lingua Turia", sector="Educación", subsector="academias de idiomas", ciudades=ciudades,
                      servicios_prioritarios=["clases de inglés"], objetivo_principal="x")


def _marcas():
    return load_marcas(REAL)


# ---------------------------------------------------------------- 1. ciudad


def test_a_ciudad_reescribe_la_pregunta():
    assert pb.a_ciudad("¿Qué academias hay en España para B2?") == "¿Qué academias hay en [CIUDAD] para B2?"
    assert pb.a_ciudad("¿Cuánto cuesta un curso de inglés?") == "¿Cuánto cuesta un curso de inglés en [CIUDAD]?"
    assert pb.a_ciudad("Busco clases") == "Busco clases en [CIUDAD]"
    assert pb.a_ciudad("Ya está en [CIUDAD]") == "Ya está en [CIUDAD]"


def test_negocio_local_pregunta_por_ciudad_en_las_familias_de_decision():
    ficha = _ficha(["Madrid"])
    banco = pb.propose_bank(ficha, _marcas(), reference=False, provider="mock", write=False)
    por_familia: dict[str, list] = {}
    for p in banco.prompts:
        por_familia.setdefault(p.prompt_id.split("-")[1], []).append(p)
    for codigo in ("DP", "CO", "DF", "PR"):
        assert all(p.instanciacion in ("ciudad", "marca") for p in por_familia[codigo]), codigo
    assert [p.instanciacion for p in por_familia["DG"]].count("generico") <= 1  # como mucho una genérica nacional
    assert all("[CIUDAD]" in p.plantilla for p in banco.prompts if p.instanciacion == "ciudad")
    assert all(pb.marker_problem(p.instanciacion, p.plantilla) == "" for p in banco.prompts)
    # familias que no cambian
    assert all(p.instanciacion == "par" or p.instanciacion == "marca" for p in por_familia["VR"] + por_familia["CM"])
    inst = pb.instantiate(banco.prompts, _marcas(), ficha)
    ciudad = [i for i in inst if i.instanciacion == "ciudad"]
    assert ciudad and all(i.ciudad == "Madrid" and "Madrid" in i.prompt and "[CIUDAD]" not in i.prompt for i in ciudad)


def test_se_instancia_una_vez_por_ciudad_de_la_ficha():
    ficha = _ficha(["Madrid", "Valencia"])
    banco = pb.propose_bank(ficha, _marcas(), reference=False, provider="mock", write=False)
    n_plantillas = sum(p.instanciacion == "ciudad" for p in banco.prompts)
    inst = [i for i in pb.instantiate(banco.prompts, _marcas(), ficha) if i.instanciacion == "ciudad"]
    assert len(inst) == 2 * n_plantillas and {i.ciudad for i in inst} == {"Madrid", "Valencia"}


def test_sin_ciudades_el_banco_no_cambia():
    sin = pb.propose_bank(_ficha([]), _marcas(), reference=False, provider="mock", write=False)
    assert all(p.instanciacion != "ciudad" or p.prompt_id.split("-")[1] == "LO" for p in sin.prompts)


def test_el_kit_conserva_su_banco():
    from geo import reference

    kit = FichaMarca(marca="Clínica Alborada Visión", web="https://alborada.example", sector="Sanidad privada · oftalmología",
                     ciudades=["Madrid", "Barcelona"], objetivo_principal="x")
    banco = pb.propose_bank(kit, [], reference=True, write=False)
    esperado = pb.read_banco_csv(reference.REFERENCE_DIR / "banco_prompts.csv")
    assert [(p.prompt_id, p.instanciacion, p.plantilla) for p in banco.prompts] == [(p.prompt_id, p.instanciacion, p.plantilla) for p in esperado]


def test_el_prompt_v2_pide_ciudad_y_la_version_depende_de_las_ciudades(monkeypatch):
    usados: list[str] = []
    monkeypatch.setattr(pb._llm, "complete_json", lambda *a, **kw: (usados.append(kw["prompt_version"]), pb.mock_proposal(_ficha(["Madrid"])))[1])
    pb.propose_bank(_ficha(["Madrid"]), _marcas(), reference=False, provider="mock", write=False)
    pb.propose_bank(_ficha([]), _marcas(), reference=False, provider="mock", write=False)
    assert usados[0] == "prompt_bank_v2" and usados[-1] == "prompt_bank_v1"
    assert "[CIUDAD]" in (Path(pb.__file__).resolve().parents[1] / "prompts" / "prompt_bank_v2.md").read_text(encoding="utf-8")


# ---------------------------------------------------------------- 2. descubrimiento con el modelo


@pytest.fixture(scope="module")
def estudio():
    return load_ejecuciones(REAL), _marcas()


def test_el_filtro_agrupa_variantes_recupera_marcas_y_descarta_inventos(estudio, monkeypatch):
    ej, marcas = estudio
    heur = {c["nombre"] for c in descubrir(ej, marcas, limite=60)}
    assert "Atención y seguimiento" not in heur  # ya lo filtra la heurística; el filtro trabaja sobre el resto
    salida = _Filtrado(marcas=[
        _MarcaFiltrada(nombre="British Council", variantes=["British Council (Cursos para adultos)"]),
        _MarcaFiltrada(nombre="Vaughan", variantes=["Método Vaughan", "Vaughan Madrid"]),  # la heurística perdía «Método Vaughan»
        _MarcaFiltrada(nombre="TEC School of English", dominio="tec-english.es"),
        _MarcaFiltrada(nombre="Marca Inventada SL"),  # no aparece en ninguna respuesta
    ])
    monkeypatch.setattr(llm, "complete_json", lambda *a, **kw: salida)
    cand, aviso = descubrir_filtrado(ej, marcas, provider="openrouter")
    nombres = [c["nombre"] for c in cand]
    assert aviso is None and "Marca Inventada SL" not in nombres
    assert nombres.count("British Council") == 1 and "British Council (Cursos para adultos)" not in nombres
    vaughan = next(c for c in cand if c["nombre"] == "Vaughan")
    assert vaughan["apariciones"] >= 1 and vaughan["evidencia_ids"] and "Perplexity" in vaughan["motores"]
    tec = next(c for c in cand if c["nombre"] == "TEC School of English")
    assert tec["apariciones"] == 3 and tec["dominio"] == "tec-english.es"


def test_si_el_filtro_falla_se_usa_la_lista_automatica_con_aviso(estudio, monkeypatch):
    ej, marcas = estudio

    def _falla(*a, **kw):
        raise llm.LLMProviderError("sin saldo")

    monkeypatch.setattr(llm, "complete_json", _falla)
    cand, aviso = descubrir_filtrado(ej, marcas, provider="openrouter")
    assert aviso == discovery.AVISO_SIN_FILTRO and cand and cand[0]["nombre"] == descubrir(ej, marcas)[0]["nombre"]
    cand_mock, aviso_mock = descubrir_filtrado(ej, marcas, provider="mock")  # con el proveedor simulado no hay llamada ni aviso
    assert aviso_mock is None and cand_mock


sys.path.insert(0, str(Path(__file__).resolve().parent / "api"))
