"""Montaje final del vídeo de la demo a partir de la captura de pantalla (captura_raw.mp4) y de eventos.json.

    python scripts/postproducir_demo.py <carpeta>

1. Alinea el reloj del guion con el vídeo con el destello magenta del principio.
2. Aplica zooms suaves 1,0→1,3 y vuelta sobre las cifras clave (según los `zooms` que anotó el guion).
3. Genera demo_preload.srt (los subtítulos siguen al vídeo: cada uno entra cuando su pantalla ya está visible) y dos MP4 de 1920×1080
   a 60 fps: demo_preload.mp4 (sin subtítulos) y demo_preload_subtitulado.mp4 (franja negra semitransparente y texto blanco).
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import textwrap
from pathlib import Path

import imageio_ffmpeg

FF = imageio_ffmpeg.get_ffmpeg_exe()
RAMPA = 0.9  # segundos de entrada y salida de cada zoom
MARGEN_DESTELLO = 0.8  # el montaje empieza 0,8 s después del inicio del destello (el guion empieza en el 0,9)


def detectar_destello(raw: Path, carpeta: Path) -> tuple[float, float]:
    """Instante en que empieza y acaba el destello magenta (U y V altos) dentro de la captura."""
    stats = carpeta / "stats_destello.txt"
    subprocess.run([FF, "-y", "-loglevel", "error", "-t", "10", "-i", str(raw), "-vf", f"signalstats,metadata=mode=print:file={stats.name}",
                    "-f", "null", "-"], cwd=carpeta, check=True)
    tiempos, u, v = [], [], []
    for linea in stats.read_text(encoding="utf-8").splitlines():
        if m := re.search(r"pts_time:([\d.]+)", linea):
            tiempos.append(float(m.group(1)))
        elif "UAVG" in linea:
            u.append(float(linea.split("=")[1]))
        elif "VAVG" in linea:
            v.append(float(linea.split("=")[1]))
    magenta = [t for t, a, b in zip(tiempos, u, v) if a > 180 and b > 180]
    if not magenta:
        raise SystemExit("No se encontró el destello de sincronía en la captura")
    return magenta[0], magenta[-1]


def suave(x: str) -> str:
    return f"(({x})*({x})*(3-2*({x})))"


def expresiones_zoom(zooms: list[dict], corte: float) -> tuple[str, str, str]:
    """Z(t), cx(t), cy(t): cada zoom es una campana suave (smoothstep) entre t0 y t1."""
    z, cx, cy = "1", "960", "540"
    for e in zooms:
        a, b = e["t0"] - corte, e["t1"] - corte
        x = f"min(clip((t-{a:.3f})/{RAMPA},0,1),clip(({b:.3f}-t)/{RAMPA},0,1))"
        w = suave(x)
        z += f"+{e['z'] - 1:.3f}*{w}"
        cx += f"+({e['cx']}-960)*{w}"
        cy += f"+({e['cy']}-540)*{w}"
    return z, cx, cy


def filtro_burbujas(burbujas: list[dict], corte: float) -> str:
    """Difumina de forma suave la esquina inferior izquierda mientras Chrome enseña la vista previa de un enlace."""
    if not burbujas:
        return ""
    activo = "+".join(f"between(t,{max(0.0, b['t0'] - corte):.2f},{max(0.0, b['t1'] - corte):.2f})" for b in burbujas)
    return (f"split=2[base][fx];[fx]crop=560:34:0:1046,gblur=sigma=11[desenfoque];"
            f"[base][desenfoque]overlay=0:1046:enable='{activo}'")


def filtro_zoom(zooms: list[dict], corte: float) -> str:
    if not zooms:
        return "null"
    z, cx, cy = expresiones_zoom(zooms, corte)
    zz = f"({z})"
    return (f"scale=w='trunc(1920*{zz}/2)*2':h='trunc(1080*{zz}/2)*2':eval=frame:flags=bicubic,"
            f"crop=1920:1080:x='min(max(({cx})*{zz}-960,0),iw-1920)':y='min(max(({cy})*{zz}-540,0),ih-1080)'")


def escribir_srt(cues: list[dict], fin: float, corte: float, destino: Path) -> None:
    bloques = []
    for i, c in enumerate(cues):
        ini = max(0.0, c["t"] - corte)
        fin_c = (cues[i + 1]["t"] - corte - 0.05) if i + 1 < len(cues) else fin - corte
        lineas = textwrap.wrap(c["texto"], 78)
        assert len(lineas) <= 2, f"El subtítulo ocupa más de 2 líneas: {c['texto']}"
        bloques.append(f"{i + 1}\n{marca(ini)} --> {marca(fin_c)}\n" + "\n".join(lineas) + "\n")
    destino.write_text("\n".join(bloques), encoding="utf-8", newline="\n")


def marca(s: float) -> str:
    ms = round(s * 1000)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


CONSERVAR_INICIO = 1.5  # de cada espera larga de la IA se conserva el principio (con el indicador de carga) y se corta el resto
CONSERVAR_FINAL = 0.3


def cortes_de_esperas(esperas: list[dict]) -> list[tuple[float, float]]:
    """Intervalos (reloj del guion) que se eliminan del montaje."""
    return [(e["t0"] + CONSERVAR_INICIO, e["t1"] - CONSERVAR_FINAL) for e in esperas if e["t1"] - e["t0"] - CONSERVAR_INICIO - CONSERVAR_FINAL > 0.5]


def reloj(t: float, cortes: list[tuple[float, float]]) -> float:
    """Instante del reloj del guion en el montaje ya recortado."""
    return t - sum(min(max(t - a, 0.0), b - a) for a, b in cortes)


def recortar_eventos(ev: dict, cortes: list[tuple[float, float]]) -> dict:
    r = lambda t: round(reloj(t, cortes), 3)
    return {**ev, "fin": r(ev["fin"]),
            "cues": [{**c, "t": r(c["t"])} for c in ev["cues"]],
            "zooms": [{**z, "t0": r(z["t0"]), "t1": r(z["t1"])} for z in ev["zooms"]],
            "burbujas": [{**b, "t0": r(b["t0"]), "t1": r(b["t1"])} for b in ev.get("burbujas", [])]}


def grafo(cortes: list[tuple[float, float]], inicio: float, cadena: str, extra: str = "") -> list[str]:
    """Argumentos de ffmpeg: recorta las esperas (trim + concat) y aplica `cadena` al resultado."""
    if not cortes:
        return ["-vf", cadena + extra]
    tramos, previo = [], 0.0
    for a, b in cortes:  # tiempos relativos al inicio del montaje (los del guion menos el margen del destello)
        tramos.append((previo, a - MARGEN_DESTELLO))
        previo = b - MARGEN_DESTELLO
    tramos.append((previo, None))
    n = len(tramos)
    partes = [f"[0:v]split={n}" + "".join(f"[s{i}]" for i in range(n))]
    for i, (a, b) in enumerate(tramos):
        fin = f":end={b:.3f}" if b is not None else ""
        partes.append(f"[s{i}]trim=start={a:.3f}{fin},setpts=PTS-STARTPTS[v{i}]")
    partes.append("".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[cortado]")
    partes.append(f"[cortado]{cadena}{extra}[salida]")
    return ["-filter_complex", ";".join(partes), "-map", "[salida]"]


def main() -> None:
    carpeta = Path(sys.argv[1]).resolve()
    raw, ev = carpeta / "captura_raw.mp4", json.loads((carpeta / "eventos.json").read_text(encoding="utf-8"))
    ini_destello, fin_destello = detectar_destello(raw, carpeta)
    cortes = cortes_de_esperas(ev.get("esperas", []))
    recortado = sum(b - a for a, b in cortes)
    ev = recortar_eventos(ev, cortes)
    print(f"esperas recortadas: {len(cortes)} · {recortado:.1f} s eliminados")
    print(f"destello: {ini_destello:.3f}–{fin_destello:.3f} s (duración {fin_destello - ini_destello + 1/60:.2f} s; esperado {ev['flash_dur']})")
    inicio = ini_destello + MARGEN_DESTELLO  # instante del vídeo en el que empieza el montaje
    duracion = ev["fin"] + recortado - MARGEN_DESTELLO
    escribir_srt(ev["cues"], ev["fin"], MARGEN_DESTELLO, carpeta / "demo_preload.srt")
    zoom = filtro_zoom(ev["zooms"], MARGEN_DESTELLO)
    burbujas = filtro_burbujas(ev.get("burbujas", []), MARGEN_DESTELLO)
    if burbujas:
        zoom = f"{burbujas},{zoom}"
    comunes = ["-y", "-loglevel", "error", "-ss", f"{inicio:.3f}", "-t", f"{duracion:.3f}", "-i", str(raw)]
    codec = ["-r", "60", "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
    subprocess.run([FF, *comunes, *grafo(cortes, inicio, zoom), *codec, "demo_preload.mp4"], cwd=carpeta, check=True)
    # franja negra semitransparente (BorderStyle=3 dibuja el recuadro con OutlineColour) y texto blanco limpio, sin contorno grueso
    estilo = ("FontName=Arial,FontSize=9,PrimaryColour=&H00FFFFFF&,OutlineColour=&H8C000000&,BorderStyle=3,Outline=4,Shadow=0,"
              "MarginV=10,Alignment=2")
    subprocess.run([FF, *comunes, *grafo(cortes, inicio, zoom, f",subtitles=demo_preload.srt:force_style='{estilo}'"), *codec, "demo_preload_subtitulado.mp4"],
                   cwd=carpeta, check=True)
    print("listo:", *sorted(p.name for p in carpeta.iterdir() if p.suffix in (".mp4", ".srt")))


if __name__ == "__main__":
    main()
