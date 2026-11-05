"""Router `acceso`: pantalla de acceso, sesión y clave propia del invitado (solo existe en el modo compartido)."""

from __future__ import annotations

import time
from typing import Any

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field

from backend.deps import get_store
from backend.errors import api_error
from backend.middleware_compartido import origen
from backend.services import compartido

router = APIRouter(prefix="/acceso")


class Codigo(BaseModel):
    codigo: str = Field(max_length=200)


class ClavePropia(BaseModel):
    clave: str = Field(max_length=500)


def _sid(request: Request) -> str | None:
    return getattr(request.state, "sesion", None)


def _con_https(request: Request) -> bool:
    return request.url.scheme == "https" or request.headers.get("x-forwarded-proto", "").lower() == "https"


def _poner_cookie(response: Response, request: Request, token: str, max_age: int) -> None:
    response.set_cookie(compartido.COOKIE, token, max_age=max_age, httponly=True, samesite="lax", secure=_con_https(request), path="/")


@router.get("/estado", summary="Estado de la sesión en el modo compartido")
def get_estado(request: Request) -> dict[str, Any]:
    if not compartido.activo():
        return {"hosted": False, "autenticado": True}
    sid = _sid(request)
    base: dict[str, Any] = {"hosted": True, "autenticado": sid is not None, "configurado": compartido.hay_codigo(),
                            "aviso_privacidad": compartido.AVISO_PRIVACIDAD}
    if sid is None:
        return base
    store = get_store()
    return {**base, "caduca": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(request.state.caduca)),
            "clave_propia": compartido.clave_de(sid) is not None, "presupuesto": compartido.estado_presupuesto(),
            "ejemplos": sorted(compartido.ids_ejemplo(store))}


@router.post("/entrar", summary="Entra con el código de acceso")
def post_entrar(body: Codigo, request: Request, response: Response) -> dict[str, Any]:
    if not compartido.activo():
        return {"ok": True}
    if not compartido.hay_codigo():
        raise api_error(503, "sin_codigo", "El modo compartido no tiene código de acceso configurado en el servidor.")
    quien = origen(request.scope)
    espera = compartido.segundos_bloqueo(quien)
    if espera:
        raise api_error(429, "demasiados_intentos", f"Demasiados intentos fallidos. Vuelve a probar en {max(1, round(espera / 60))} min.", {"reintentar_en_s": espera})
    from geo import settings as gs

    if not compartido.verificar_codigo(body.codigo.strip(), gs.get("ACCESS_CODE_HASH")):
        compartido.anotar_fallo(quien)
        raise api_error(401, "codigo_incorrecto", "El código no es correcto.")
    compartido.limpiar_fallos(quien)
    token, exp = compartido.crear_sesion()
    _poner_cookie(response, request, token, compartido.duracion_sesion_s())
    return {"ok": True}


@router.post("/salir", summary="Cierra la sesión")
def post_salir(request: Request, response: Response) -> dict[str, bool]:
    sid = _sid(request)
    if sid:
        compartido.quitar_clave(sid)
    response.delete_cookie(compartido.COOKIE, path="/")
    return {"ok": True}


@router.put("/clave", summary="Clave propia de OpenRouter, solo para esta sesión (en memoria)")
def put_clave(body: ClavePropia, request: Request) -> dict[str, bool]:
    sid = _sid(request)
    if not sid:
        raise api_error(401, "no_autenticado", "Necesitas el código de acceso para usar la aplicación.")
    compartido.poner_clave(sid, body.clave)
    return {"clave_propia": True}


@router.delete("/clave", summary="Vuelve a usar la clave del anfitrión")
def delete_clave(request: Request) -> dict[str, bool]:
    sid = _sid(request)
    if sid:
        compartido.quitar_clave(sid)
    return {"clave_propia": False}
