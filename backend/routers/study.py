"""Router `study`."""

from __future__ import annotations

from typing import Any
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from backend.api_models import StudyConfig
from backend.deps import get_store
from backend.errors import api_error, not_found, unprocessable
from backend.services import estimates, inputs, study_files as sf
from backend.services.store import ProjectStore

router = APIRouter()


@router.post("/projects/{id}/study/upload", summary="Sube CSV (varios); informe de validación por archivo")
async def post_projects_id_study_upload(
    id: str,
    archivos: list[UploadFile] = File(...),
    store: ProjectStore = Depends(get_store),
) -> Any:
    store.require(id)
    files = []
    for a in archivos:
        data = await a.read()
        files.append((a.filename or "archivo.csv", data))
    res = inputs.upload_csvs(store, id, files)
    inputs.refresh_readiness(store, id)
    return res


@router.get("/projects/{id}/study/summary", summary="Resumen del estudio cargado o generado")
def get_projects_id_study_summary(
    id: str,
    store: ProjectStore = Depends(get_store),
) -> Any:
    store.require(id)
    study = store.study_dir(id)
    if not all(sf.study_file(study, k).exists() for k in sf.REQUIRED):
        raise not_found("El resumen del estudio")
    return sf.study_summary(study)


def _proposal_error(exc: Exception) -> HTTPException:
    """Traduce un fallo del proveedor o de la validación de una propuesta a un error visible para la interfaz."""
    from geo.llm import LLMCallLimitError, LLMConfigError, LLMProviderError
    from geo.study.brands import ProposalError

    if isinstance(exc, LLMConfigError):
        return api_error(502, "proveedor_ia", str(exc))
    if isinstance(exc, (LLMProviderError, LLMCallLimitError)):
        return api_error(502, "proveedor_ia_no_disponible", f"El proveedor de IA no respondió: {exc}")
    if isinstance(exc, ProposalError):
        return api_error(502, "propuesta_no_valida", str(exc))
    raise exc


@router.post("/projects/{id}/study/brands/propose", summary="Propuesta de marcas (síncrono, timeout 90 s)")
def post_projects_id_study_brands_propose(
    id: str,
    store: ProjectStore = Depends(get_store),
) -> Any:
    store.require(id)
    study = store.study_dir(id)
    ficha = inputs.current_ficha(store, id)
    if ficha is None:
        raise unprocessable("ficha_no_disponible", "Falta la ficha de la marca: sube el brief o los datos del prospecto antes de proponer marcas.")
    from geo.study import brands as study_brands

    try:
        prop = study_brands.propose_brands(ficha, study_dir=study, brief_text=inputs.read_brief(store, id), write=True)
    except Exception as exc:
        raise _proposal_error(exc) from exc
    return {"marcas": [m.model_dump() for m in prop.marcas]}


@router.put("/projects/{id}/study/brands", summary="Guarda las marcas editadas")
def put_projects_id_study_brands(
    id: str,
    body: dict[str, Any],
    store: ProjectStore = Depends(get_store),
) -> Any:
    store.require(id)
    marcas = body.get("marcas", [])
    ficha = inputs.current_ficha(store, id)
    marca_nom = ficha.marca if ficha else None
    decl = list(ficha.competidores_declarados or []) if ficha else []
    probs = sf.validate_brands(marcas, marca_nom, decl)
    if probs:
        raise unprocessable("marcas_invalidas", "; ".join(probs), {"errores": probs})
    study = store.study_dir(id)
    sf.write_brands(study, marcas)
    return {"marcas": marcas}


@router.get("/projects/{id}/study/brands", summary="Marcas del estudio")
def get_projects_id_study_brands(
    id: str,
    store: ProjectStore = Depends(get_store),
) -> Any:
    store.require(id)
    study = store.study_dir(id)
    return {"marcas": sf.read_brands(study)}


@router.post("/projects/{id}/study/prompts/propose", summary="Propuesta de banco de prompts")
def post_projects_id_study_prompts_propose(
    id: str,
    store: ProjectStore = Depends(get_store),
) -> Any:
    store.require(id)
    study = store.study_dir(id)
    ficha = inputs.current_ficha(store, id)
    if ficha is None:
        raise unprocessable("ficha_no_disponible", "Falta la ficha de la marca: sube el brief o los datos del prospecto antes de proponer el banco.")
    marcas_csv = sf.study_file(study, "marcas")
    if not marcas_csv.exists():
        raise unprocessable("marcas_no_definidas", "Propón o sube primero las marcas del estudio: el banco de prompts se construye a partir de ellas.")
    from geo.study import brands as study_brands
    from geo.study import prompt_bank

    try:
        prop = prompt_bank.propose_bank(ficha, study_brands.read_marcas_csv(marcas_csv), study_dir=study,
                                        brief_text=inputs.read_brief(store, id), write=True)
    except Exception as exc:
        raise _proposal_error(exc) from exc
    return {"prompts": [p.model_dump() for p in prop.prompts]}


@router.put("/projects/{id}/study/prompts", summary="Guarda el banco editado")
def put_projects_id_study_prompts(
    id: str,
    body: dict[str, Any],
    store: ProjectStore = Depends(get_store),
) -> Any:
    store.require(id)
    prompts = body.get("prompts", [])
    study = store.study_dir(id)
    marcas_objs = sf.read_brands(study)
    marcas_names = [m["nombre"] for m in marcas_objs]
    probs = sf.validate_prompts(prompts, marcas_names)
    if probs:
        raise unprocessable("prompts_invalidos", "; ".join(probs), {"errores": probs})
    ficha = inputs.current_ficha(store, id)
    sector = ficha.sector if ficha else ""
    sf.write_prompts(study, prompts, sector=sector)
    return {"prompts": prompts}


@router.get("/projects/{id}/study/prompts", summary="Banco de prompts del estudio")
def get_projects_id_study_prompts(
    id: str,
    store: ProjectStore = Depends(get_store),
) -> Any:
    store.require(id)
    study = store.study_dir(id)
    return {"prompts": sf.read_prompts(study)}


@router.get("/projects/{id}/study/prompts/instances", summary="Vista previa de la instanciación")
def get_projects_id_study_prompts_instances(
    id: str,
    store: ProjectStore = Depends(get_store),
) -> Any:
    store.require(id)
    instances = estimates.study_instances(store, id)
    return {"instancias": instances}


@router.put("/projects/{id}/study/config", summary="Tamaño, motores y repeticiones")
def put_projects_id_study_config(
    id: str,
    body: StudyConfig,
    store: ProjectStore = Depends(get_store),
) -> Any:
    store.require(id)
    if not body.motores:
        raise unprocessable("motores_vacios", "Elige al menos un motor para el estudio.")
    if not 1 <= body.repeticiones <= 5:
        raise unprocessable("repeticiones_no_validas", "Las repeticiones deben estar entre 1 y 5.")
    study = store.study_dir(id)
    sf.write_config(study, body.model_dump())
    # Guardar la configuración del estudio indica que los datos se generarán en vivo (salvo que ya haya CSV subidos).
    if store.require(id).get("origen_datos") != "csv" or not inputs.study_ready(store, id):
        store.update(id, origen_datos="vivo")
    inputs.refresh_readiness(store, id)
    return sf.read_config(study)


@router.get("/projects/{id}/study/config", summary="Configuración del estudio")
def get_projects_id_study_config(
    id: str,
    store: ProjectStore = Depends(get_store),
) -> Any:
    store.require(id)
    study = store.study_dir(id)
    return sf.read_config(study)
