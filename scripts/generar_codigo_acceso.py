"""Genera el hash del código de acceso del modo compartido.

    python scripts/generar_codigo_acceso.py                 pide el código por teclado (no se ve al escribir)
    python scripts/generar_codigo_acceso.py --aleatorio     inventa un código legible y lo muestra una sola vez
    python scripts/generar_codigo_acceso.py --escribir      guarda ACCESS_CODE_HASH en .env (con geo.settings.save)

Sin --escribir imprime la línea `ACCESS_CODE_HASH=…` para pegarla en .env. En .env solo se guarda el hash, nunca el código.
Cambiar el código cierra todas las sesiones abiertas.
"""

from __future__ import annotations

import argparse
import getpass
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.services.compartido import generar_hash  # noqa: E402
from geo import settings as gs  # noqa: E402

PALABRAS = ("roble", "nube", "faro", "cobre", "bruma", "lince", "tango", "arena", "pino", "ola", "sal", "luna", "trigo", "hielo", "plata", "mirlo")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--aleatorio", action="store_true", help="genera un código de tres palabras y un número")
    ap.add_argument("--escribir", action="store_true", help="guarda el hash en .env")
    args = ap.parse_args()

    if args.aleatorio:
        codigo = "-".join(secrets.choice(PALABRAS) for _ in range(3)) + f"-{secrets.randbelow(900) + 100}"
        print(f"\nCódigo de acceso (anótalo ahora, no se vuelve a mostrar): {codigo}\n")
    else:
        codigo = getpass.getpass("Código de acceso (mínimo 8 caracteres): ")
        if len(codigo) < 8:
            print("Demasiado corto: usa al menos 8 caracteres.", file=sys.stderr)
            return 1
        if getpass.getpass("Repítelo: ") != codigo:
            print("No coinciden.", file=sys.stderr)
            return 1

    linea = f"ACCESS_CODE_HASH={generar_hash(codigo)}"
    if args.escribir:
        gs.save({"ACCESS_CODE_HASH": linea.split("=", 1)[1]})
        print(f"Hash guardado en {gs.ENV_PATH}. Reinicia la app para que lo use.")
    else:
        print("Pega esta línea en .env (y reinicia la app):\n\n" + linea)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
