"""Crea la app FastAPI, monta los routers bajo /api y sirve frontend/dist en /."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse

from backend.api_models import Health
from backend.deps import VERSION, get_runner, get_store
from backend.middleware_compartido import MiddlewareCompartido
from backend.routers import acceso, checkpoints, estimates, exports, inputs, projects, results, run, settings, study, traces
from backend.services import compartido
from backend.services.example import ensure_example

ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIST = ROOT / "frontend" / "dist"


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    compartido.instalar()
    if compartido.activo() and not compartido.hay_codigo():
        logging.getLogger(__name__).error("HOSTED=1 sin ACCESS_CODE_HASH: nadie podrá entrar. Genera el código con scripts/generar_codigo_acceso.py")
    try:
        ensure_example(get_store(), get_runner())
    except Exception:  # el ejemplo nunca impide arrancar la aplicación
        logging.getLogger(__name__).exception("No se pudo preparar el proyecto de ejemplo")
    yield


_COMPARTIDO = compartido.activo()  # en modo compartido no hay documentación de la API
app = FastAPI(title="Preload API", version=VERSION, docs_url=None if _COMPARTIDO else "/api/docs",
              openapi_url=None if _COMPARTIDO else "/api/openapi.json", redoc_url=None, lifespan=lifespan)
app.add_middleware(MiddlewareCompartido)


def _error(status: int, code: str, message: str, detail: dict | None = None) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message, "detail": detail or {}}})


@app.exception_handler(HTTPException)
async def http_error(_: Request, exc: HTTPException) -> JSONResponse:
    if isinstance(exc.detail, dict) and "code" in exc.detail:
        d = exc.detail
        return _error(exc.status_code, d["code"], d.get("message", ""), d.get("detail"))
    return _error(exc.status_code, "error", str(exc.detail))


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    return _error(422, "entrada_invalida", "Los datos enviados no son válidos.", {"errores": exc.errors()})


@app.get("/api/health", response_model=Health)
def health() -> Health:
    return Health(ok=True, version=VERSION)


for module in (acceso, projects, inputs, study, run, checkpoints, results, exports, settings, estimates, traces):
    app.include_router(module.router, prefix="/api")

SIN_CACHE = {"Cache-Control": "no-cache"}  # el navegador revalida index.html cada vez (los assets llevan hash)


@app.get("/{ruta:path}", include_in_schema=False)
def aplicacion_web(ruta: str) -> FileResponse:
    """Sirve el frontend compilado: el fichero estático si existe y, para cualquier otra ruta de la SPA, `index.html`.

    Así F5 y los enlaces directos (`/proyectos/<id>/diagnostico`) funcionan. `/api/*` no entra aquí: si la ruta de la API
    no existe responde el 404 JSON de siempre, y un fichero con extensión que falta (`/logo.png`) es un 404 real.
    """
    raiz = FRONTEND_DIST.resolve()
    if ruta == "api" or ruta.startswith("api/") or not (raiz / "index.html").is_file():
        raise HTTPException(status_code=404, detail="No encontrado")
    candidato = (raiz / ruta).resolve()
    if ruta and candidato.is_file() and raiz in candidato.parents:
        # Los ficheros con hash en el nombre (assets/) pueden cachearse; index.html no, para no servir una versión vieja
        return FileResponse(candidato, headers=SIN_CACHE if candidato.name == "index.html" else None)
    if Path(ruta).suffix:
        raise HTTPException(status_code=404, detail="No encontrado")
    return FileResponse(raiz / "index.html", headers=SIN_CACHE)
