"""Middleware ASGI del modo compartido: exige la sesión, aplica las reglas del invitado y propaga su clave propia.

Es ASGI puro (no BaseHTTPMiddleware) para que la clave de la sesión viaje en el contexto hasta el endpoint y sus hilos.
Sin HOSTED no hace nada.
"""

from __future__ import annotations

import json
import re
from http.cookies import SimpleCookie
from typing import Any

from backend.deps import get_store
from backend.services import compartido
from geo import settings as gs

ABIERTAS = {"/api/health", "/api/acceso/estado", "/api/acceso/entrar", "/api/acceso/salir"}
OCULTAS = ("/api/docs", "/api/openapi.json", "/api/redoc")
RUTA_PROYECTO = re.compile(r"^/api/projects/([^/]+)(/.*)?$")
# POST que solo calculan (no escriben nada) y se pueden usar en un ejemplo
POST_DE_LECTURA = {"/plan/simulate"}
SOLO_ANFITRION = re.compile(r"^/(quality|traces)(/|$)")  # «Calidad y trazas» no se enseña al invitado


def origen(scope: dict[str, Any]) -> str:
    """Origen de la petición: el túnel (Cloudflare) pone la IP real en estas cabeceras; la app solo escucha en local."""
    cab = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
    return cab.get("cf-connecting-ip") or (cab.get("x-forwarded-for", "").split(",")[0].strip()) or (scope.get("client") or ("local", 0))[0]


def cookie_de(scope: dict[str, Any]) -> str | None:
    for k, v in scope.get("headers", []):
        if k == b"cookie":
            c = SimpleCookie()
            try:
                c.load(v.decode("latin-1"))
            except Exception:
                return None
            if compartido.COOKIE in c:
                return c[compartido.COOKIE].value
    return None


async def _responder(send: Any, status: int, codigo: str, mensaje: str, detalle: dict | None = None) -> None:
    cuerpo = json.dumps({"error": {"code": codigo, "message": mensaje, "detail": detalle or {}}}, ensure_ascii=False).encode("utf-8")
    await send({"type": "http.response.start", "status": status, "headers": [(b"content-type", b"application/json; charset=utf-8"),
                                                                                (b"content-length", str(len(cuerpo)).encode())]})
    await send({"type": "http.response.body", "body": cuerpo})


class MiddlewareCompartido:
    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] != "http" or not compartido.activo():
            return await self.app(scope, receive, send)
        ruta, metodo = scope["path"], scope["method"]
        sesion = compartido.validar_sesion(cookie_de(scope))
        sid = sesion[0] if sesion else None
        scope.setdefault("state", {})["sesion"] = sid
        scope["state"]["caduca"] = sesion[1] if sesion else None
        if ruta.startswith(OCULTAS):
            return await _responder(send, 404, "no_encontrado", "No encontrado")
        if ruta.startswith("/api/") and ruta not in ABIERTAS:
            if sid is None:
                return await _responder(send, 401, "no_autenticado", "Necesitas el código de acceso para usar la aplicación.")
            bloqueo = self._reglas(ruta, metodo, sid, scope.get("query_string", b"").decode("latin-1"))
            if bloqueo:
                return await _responder(send, *bloqueo)
        token = gs.fijar_clave_sesion(compartido.clave_de(sid))
        try:
            await self.app(scope, receive, send)
        finally:
            gs._CLAVE_SESION.reset(token)

    @staticmethod
    def _reglas(ruta: str, metodo: str, sid: str, consulta: str = "") -> tuple[int, str, str] | None:
        if ruta == "/api/settings" and metodo not in ("GET", "HEAD"):
            return 403, "solo_lectura", "Los ajustes son de solo lectura en el modo compartido."
        if ruta == "/api/settings/test":
            return 403, "solo_lectura", "La prueba de conexión no está disponible en el modo compartido."
        if ruta.startswith("/api/estimates/"):  # las estimaciones piden el proyecto en la consulta
            from urllib.parse import parse_qs

            pid_q = (parse_qs(consulta).get("project_id") or [""])[0]
            if pid_q and not compartido.es_visible(get_store(), pid_q, sid):
                return 404, "proyecto_no_encontrado", "No existe ese proyecto."
            return None
        m = RUTA_PROYECTO.match(ruta)
        if not m:
            return None
        pid, resto = m.group(1), m.group(2) or ""
        if SOLO_ANFITRION.match(resto):
            return 403, "no_disponible", "Esta sección no está disponible en el modo compartido."
        store = get_store()
        ejemplos = compartido.ids_ejemplo(store)
        if not compartido.es_visible(store, pid, sid, ejemplos):
            return 404, "proyecto_no_encontrado", "No existe ese proyecto."
        if pid in ejemplos and metodo not in ("GET", "HEAD") and not (metodo == "POST" and resto in POST_DE_LECTURA):
            return 403, "ejemplo_solo_lectura", "Este proyecto de ejemplo es de solo lectura. Crea un proyecto propio para probar la herramienta."
        return None
