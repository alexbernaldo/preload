"""Convierte la grabación (webm) en MP4 1920×1080, genera el .srt y una versión con los subtítulos incrustados.

Uso: python scripts/subtitular_demo.py <carpeta_con_demo_preload.webm>
Necesita ffmpeg con libass y libx264 (`pip install imageio-ffmpeg` trae uno).
"""

from __future__ import annotations

import subprocess
import sys
import textwrap
from pathlib import Path

import imageio_ffmpeg

CUES = [
    ("00:00:00", "00:00:20", "Cada vez más gente pregunta a ChatGPT, Gemini, Claude o Perplexity qué elegir. Si tu marca no sale, no entra en la decisión."),
    ("00:00:20", "00:00:55", "Con la marca, el sector y la ciudad, Preload propone competidores y preguntas reales. El consultor lo revisa y ve el coste antes de lanzar."),
    ("00:00:55", "00:01:20", "192 respuestas reales de los cuatro asistentes, con el modelo exacto y las fuentes citadas."),
    ("00:01:20", "00:01:40", "Sin nombrarla, International House aparece en el 21 % de las respuestas: cuarta de seis. En ChatGPT y Claude, solo un 10 %."),
    ("00:01:40", "00:01:55", "Cuando se la nombra, la IA la valora muy bien: aparece en el 98 % y solo un 12,5 % son advertencias."),
    ("00:01:55", "00:02:20", "La IA recomienda 22 academias que no estaban en el radar."),
    ("00:02:20", "00:02:45", "Cada hallazgo lleva su cifra y sus evidencias. El consultor aprueba en cuatro puntos de control."),
    ("00:02:45", "00:03:15", "Propuesta lista para enviar. Un revisor comprueba que cada cifra existe en los datos: 52 de 52."),
    ("00:03:15", "00:03:30", "Estudio completo con cuatro asistentes: menos de 2 €. El código calcula, la IA interpreta, el consultor decide."),
]

carpeta = Path(sys.argv[1]).resolve()
ff = imageio_ffmpeg.get_ffmpeg_exe()
srt = "\n".join(f"{i}\n{a},000 --> {b},000\n" + "\n".join(textwrap.wrap(t, 70)) + "\n" for i, (a, b, t) in enumerate(CUES, 1))
(carpeta / "demo_preload.srt").write_text(srt, encoding="utf-8", newline="\n")
escala = "scale=1920:1080:flags=lanczos"
subprocess.run([ff, "-y", "-loglevel", "error", "-i", "demo_preload.webm", "-r", "25", "-vf", escala, "-c:v", "libx264", "-preset", "medium", "-crf", "18",
                "-pix_fmt", "yuv420p", "-movflags", "+faststart", "demo_preload.mp4"], cwd=carpeta, check=True)
estilo = "FontName=Arial,FontSize=12,PrimaryColour=&H00FFFFFF&,OutlineColour=&H00000000&,BorderStyle=1,Outline=1,Shadow=1,MarginV=14,Alignment=2"
subprocess.run([ff, "-y", "-loglevel", "error", "-i", "demo_preload.mp4", "-vf", f"subtitles=demo_preload.srt:force_style='{estilo}'", "-c:v", "libx264",
                "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart", "demo_preload_subtitulado.mp4"], cwd=carpeta, check=True)
print("listo:", *sorted(p.name for p in carpeta.iterdir()))
