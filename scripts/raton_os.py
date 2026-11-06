"""Mueve el cursor REAL de Windows con trayectorias humanas (curvas de Bézier, aceleración y frenado, ajuste final).

Lo usa scripts/grabar_demo.mjs como proceso auxiliar: lee órdenes de la entrada estándar, una por línea, y responde «ok»:

    move X Y DURACION   mueve el cursor a (X, Y) en pantalla (píxeles físicos) durante DURACION segundos
    click               pulsa y suelta el botón izquierdo
    pos                 responde «ok X Y» con la posición actual
    quit

Solo Windows (ctypes + user32).
"""

from __future__ import annotations

import ctypes
import math
import random
import sys
import time
from ctypes import wintypes

user32 = ctypes.windll.user32
user32.SetProcessDPIAware()  # coordenadas físicas: 1920×1080 aunque el sistema escale al 125 %
ctypes.windll.winmm.timeBeginPeriod(1)  # temporizador de 1 ms: movimiento a 120 Hz sin saltos

MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP = 0x0002, 0x0004
random.seed(7)  # trayectorias distintas en cada gesto pero repetibles entre grabaciones


def posicion() -> tuple[float, float]:
    p = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(p))
    return float(p.x), float(p.y)


def poner(x: float, y: float) -> None:
    user32.SetCursorPos(int(round(x)), int(round(y)))


def suave(t: float) -> float:
    """Aceleración y frenado (ease-in-out cúbico)."""
    return 4 * t * t * t if t < 0.5 else 1 - pow(-2 * t + 2, 3) / 2


def bezier(p0, p1, p2, p3, t):
    u = 1 - t
    return (
        u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
        u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1],
    )


def esperar_hasta(t_objetivo: float) -> None:
    while True:
        falta = t_objetivo - time.perf_counter()
        if falta <= 0:
            return
        time.sleep(min(falta, 0.002) if falta > 0.002 else 0)


def recorrer(origen, destino, dur: float, curvatura: float = 1.0) -> None:
    """Trayectoria curva de `origen` a `destino` en `dur` segundos, con una velocidad que sube y baja."""
    dx, dy = destino[0] - origen[0], destino[1] - origen[1]
    dist = math.hypot(dx, dy)
    if dist < 1:
        return
    nx, ny = -dy / dist, dx / dist  # normal a la recta: la curva se abomba hacia un lado
    lado = random.choice((-1, 1)) * curvatura * min(dist * 0.18, 140) * random.uniform(0.6, 1.2)
    c1 = (origen[0] + dx * 0.28 + nx * lado, origen[1] + dy * 0.28 + ny * lado)
    c2 = (origen[0] + dx * 0.72 + nx * lado * 0.55, origen[1] + dy * 0.72 + ny * lado * 0.55)
    t0 = time.perf_counter()
    paso = 1 / 120
    n = max(6, int(dur / paso))
    for i in range(1, n + 1):
        esperar_hasta(t0 + dur * i / n)
        x, y = bezier(origen, c1, c2, destino, suave(i / n))
        poner(x, y)


def mover(x: float, y: float, dur: float) -> None:
    o = posicion()
    dist = math.hypot(x - o[0], y - o[1])
    if dist < 2:
        return
    # el ojo humano pasa un poco de largo en los gestos largos y corrige al llegar
    sobre = min(7.0, dist * 0.012) * random.uniform(0.5, 1.0)
    ang = math.atan2(y - o[1], x - o[0])
    pico = (x + math.cos(ang) * sobre, y + math.sin(ang) * sobre)
    recorrer(o, pico, dur * 0.9)
    recorrer(posicion(), (x, y), max(0.09, dur * 0.12), curvatura=0.2)
    poner(x, y)


def pulsar() -> None:
    user32.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
    time.sleep(random.uniform(0.05, 0.09))
    user32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)


def responder(texto: str) -> None:
    sys.stdout.write(texto + "\n")
    sys.stdout.flush()


for linea in sys.stdin:
    partes = linea.split()
    if not partes:
        continue
    orden = partes[0]
    if orden == "move":
        mover(float(partes[1]), float(partes[2]), float(partes[3]))
        responder("ok")
    elif orden == "click":
        pulsar()
        responder("ok")
    elif orden == "pos":
        x, y = posicion()
        responder(f"ok {x:.0f} {y:.0f}")
    elif orden == "quit":
        break
ctypes.windll.winmm.timeEndPeriod(1)
