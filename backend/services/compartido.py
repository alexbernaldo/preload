"""Modo compartido (HOSTED=1): la app se enseña a un invitado por un túnel, desde el equipo del anfitrión.

Reúne lo que solo existe en ese modo: código de acceso (hash en .env), sesión en cookie firmada con caducidad, límite de intentos
fallidos, tope de gasto con la clave del anfitrión (persistido en disco), claves propias del invitado (solo en memoria) y la regla
de qué proyectos ve y puede tocar cada sesión. Sin HOSTED nada de esto se activa y la app funciona como siempre.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import threading
import time
from pathlib import Path
from typing import Any

from geo import openrouter as orc
from geo import settings as gs

COOKIE = "preload_sesion"
ITERACIONES = 200_000
INTENTOS_MAX = 5  # fallos por origen antes del bloqueo
INTENTOS_GLOBAL_MAX = 25  # fallos totales (por si alguien cambia de origen)
VENTANA_S = 15 * 60
LONGITUD_MIN_CLAVE = 20

AVISO_PRIVACIDAD = ("No subáis datos personales. Lo que creéis se guarda en este equipo y podéis borrarlo cuando queráis.")


def activo() -> bool:
    return gs.hosted()


# ------------------------------------------------------------------ código de acceso
def generar_hash(codigo: str) -> str:
    """`pbkdf2_sha256:iteraciones:sal:hash` (hexadecimal; sin símbolos que .env interprete)."""
    sal = secrets.token_bytes(16)
    h = hashlib.pbkdf2_hmac("sha256", codigo.encode("utf-8"), sal, ITERACIONES)
    return f"pbkdf2_sha256:{ITERACIONES}:{sal.hex()}:{h.hex()}"


def verificar_codigo(codigo: str, guardado: str) -> bool:
    try:
        algoritmo, it, sal, esperado = guardado.strip().split(":")
        if algoritmo != "pbkdf2_sha256":
            return False
        h = hashlib.pbkdf2_hmac("sha256", (codigo or "").encode("utf-8"), bytes.fromhex(sal), int(it))
        return hmac.compare_digest(h.hex(), esperado)
    except (ValueError, TypeError):
        return False


def hay_codigo() -> bool:
    return bool(gs.get("ACCESS_CODE_HASH").strip())


# ------------------------------------------------------------------ carpeta propia del modo compartido
def carpeta() -> Path:
    from backend.deps import get_data_dir

    d = get_data_dir().parent / "compartido"
    d.mkdir(parents=True, exist_ok=True)
    return d


_LOCK = threading.Lock()
_secreto_cache: dict[str, bytes] = {}


def _secreto() -> bytes:
    """Secreto de firma de las cookies: aleatorio, persistido en disco y ligado al hash del código (cambiar el código cierra todas las sesiones)."""
    ruta = carpeta() / "secreto"
    clave = str(ruta)
    if clave not in _secreto_cache:
        if not ruta.exists():
            ruta.write_bytes(secrets.token_bytes(32))
        _secreto_cache[clave] = ruta.read_bytes()
    return hmac.new(_secreto_cache[clave], gs.get("ACCESS_CODE_HASH").encode("utf-8"), hashlib.sha256).digest()


# ------------------------------------------------------------------ sesiones (cookie firmada)
def _firma(carga: str) -> str:
    return hmac.new(_secreto(), carga.encode("utf-8"), hashlib.sha256).hexdigest()


def duracion_sesion_s() -> int:
    return max(1, int(gs.get_float("SESSION_HOURS") * 3600))


def crear_sesion() -> tuple[str, float]:
    sid = secrets.token_hex(8)
    exp = time.time() + duracion_sesion_s()
    carga = f"{sid}.{int(exp)}"
    return f"{carga}.{_firma(carga)}", exp


def validar_sesion(token: str | None) -> tuple[str, float] | None:
    """(sid, caducidad) si la cookie es auténtica y no ha caducado."""
    if not token or not hay_codigo():
        return None
    try:
        sid, exp, firma = token.split(".")
        if not hmac.compare_digest(firma, _firma(f"{sid}.{exp}")):
            return None
        if float(exp) < time.time():
            return None
        return sid, float(exp)
    except (ValueError, TypeError):
        return None


# ------------------------------------------------------------------ intentos fallidos
_fallos: dict[str, list[float]] = {}
_fallos_global: list[float] = []


def _purgar(lista: list[float], ahora: float) -> None:
    lista[:] = [t for t in lista if ahora - t < VENTANA_S]


def segundos_bloqueo(origen: str) -> int:
    """Segundos que faltan para poder reintentar (0 si no está bloqueado)."""
    ahora = time.time()
    with _LOCK:
        propios = _fallos.setdefault(origen, [])
        _purgar(propios, ahora)
        _purgar(_fallos_global, ahora)
        esperas = []
        if len(propios) >= INTENTOS_MAX:
            esperas.append(propios[0] + VENTANA_S - ahora)
        if len(_fallos_global) >= INTENTOS_GLOBAL_MAX:
            esperas.append(_fallos_global[0] + VENTANA_S - ahora)
    return int(max(esperas)) + 1 if esperas else 0


def anotar_fallo(origen: str) -> None:
    ahora = time.time()
    with _LOCK:
        _fallos.setdefault(origen, []).append(ahora)
        _fallos_global.append(ahora)


def limpiar_fallos(origen: str) -> None:
    with _LOCK:
        _fallos.pop(origen, None)


def reiniciar_estado() -> None:
    """Solo para tests: olvida intentos, claves propias y secreto en caché."""
    with _LOCK:
        _fallos.clear()
        _fallos_global.clear()
        _claves.clear()
        _secreto_cache.clear()


# ------------------------------------------------------------------ clave propia del invitado (solo en memoria)
_claves: dict[str, str] = {}


def clave_de(sid: str | None) -> str | None:
    return _claves.get(sid) if sid else None


def poner_clave(sid: str, clave: str) -> None:
    clave = (clave or "").strip()
    if len(clave) < LONGITUD_MIN_CLAVE or re.search(r"\s", clave):
        from backend.errors import unprocessable

        raise unprocessable("clave_invalida", "La clave no parece una clave de OpenRouter (empieza por «sk-or-» y no lleva espacios).")
    _claves[sid] = clave


def quitar_clave(sid: str) -> None:
    _claves.pop(sid, None)


# ------------------------------------------------------------------ gasto con la clave del anfitrión
def _fichero_gasto() -> Path:
    return carpeta() / "gasto.json"


def limite_eur() -> float:
    return gs.get_float("SHARED_BUDGET_EUR")


def gastado_eur() -> float:
    try:
        return float(json.loads(_fichero_gasto().read_text(encoding="utf-8")).get("gastado_eur", 0.0))
    except (OSError, ValueError):
        return 0.0


def registrar_gasto(eur: float) -> None:
    with _LOCK:
        total = gastado_eur() + max(0.0, float(eur))
        tmp = _fichero_gasto().with_suffix(".tmp")
        tmp.write_text(json.dumps({"gastado_eur": round(total, 6), "actualizado": time.strftime("%Y-%m-%dT%H:%M:%S")}), encoding="utf-8")
        tmp.replace(_fichero_gasto())


def _eur(x: float) -> str:
    return f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") + " €"


def mensaje_limite() -> str:
    return (f"Se ha alcanzado el límite de gasto del modo compartido ({_eur(limite_eur())}). Puedes seguir viendo los ejemplos y tus proyectos, "
            "o poner tu propia clave de OpenRouter en Ajustes para lanzar estudios con tu cuenta.")


def guardia_gasto() -> None:
    """Se llama antes de cada llamada de pago con la clave del anfitrión."""
    if gastado_eur() >= limite_eur():
        raise orc.OpenRouterError(mensaje_limite(), status=402, retryable=False)


def comprobar_lanzamiento(estimado_eur: float) -> None:
    """Antes de lanzar un análisis con la clave del anfitrión: que el tope compartido cubra la estimación."""
    if not activo() or gs.clave_sesion() or estimado_eur <= 0:
        return
    restante = limite_eur() - gastado_eur()
    if estimado_eur > restante:
        from backend.errors import unprocessable

        if restante <= 0:
            raise unprocessable("presupuesto_compartido", mensaje_limite(), {"limite_eur": limite_eur(), "gastado_eur": gastado_eur()})
        raise unprocessable(
            "presupuesto_compartido",
            f"Este análisis se estima en {_eur(estimado_eur)} y al modo compartido le quedan {_eur(max(restante, 0.0))} del límite de {_eur(limite_eur())}. "
            "Prueba con un estudio más pequeño o pon tu propia clave de OpenRouter en Ajustes.",
            {"limite_eur": limite_eur(), "gastado_eur": gastado_eur(), "estimado_eur": estimado_eur})


def estado_presupuesto() -> dict[str, Any]:
    g, lim = gastado_eur(), limite_eur()
    return {"limite_eur": round(lim, 2), "gastado_eur": round(g, 4), "restante_eur": round(max(lim - g, 0.0), 4), "agotado": g >= lim}


def instalar() -> None:
    """Conecta el tope compartido con las llamadas a OpenRouter (solo en modo compartido)."""
    if activo():
        orc.GUARDIA_GASTO = guardia_gasto
        orc.REGISTRO_GASTO = registrar_gasto
    else:
        orc.GUARDIA_GASTO = None
        orc.REGISTRO_GASTO = None


# ------------------------------------------------------------------ proyectos de ejemplo y propiedad
def ids_ejemplo(store: Any) -> set[str]:
    """Proyectos visibles en solo lectura para el invitado: el del kit y los nombrados en SHARED_EXAMPLES."""
    from backend.services.example import example_id

    ids: set[str] = set()
    kit = example_id(store)
    if kit:
        ids.add(kit)
    nombres = {n.strip() for n in gs.get("SHARED_EXAMPLES").split("|") if n.strip()}
    for p in store.list(archivados=True):
        if p.get("nombre") in nombres:
            ids.add(p["id"])
    return ids


def es_visible(store: Any, pid: str, sid: str | None, ejemplos: set[str] | None = None) -> bool:
    if not store.exists(pid):
        return False
    if pid in (ejemplos if ejemplos is not None else ids_ejemplo(store)):
        return True
    return bool(sid) and store.require(pid).get("propietario") == sid
