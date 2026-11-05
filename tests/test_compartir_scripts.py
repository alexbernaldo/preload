"""Scripts, documentación y plantilla de entorno del modo compartido (sin red y sin abrir ningún túnel)."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

from backend.middleware_compartido import cookie_de, origen
from backend.services import compartido
from geo import settings as gs

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
DOC = (ROOT / "docs" / "compartir.md").read_text(encoding="utf-8")


# ---------------------------------------------------------------- generador del código
@pytest.fixture
def generador(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    sys.path.insert(0, str(SCRIPTS))
    import generar_codigo_acceso as g

    monkeypatch.setattr(gs, "ENV_PATH", tmp_path / ".env")
    monkeypatch.delenv("ACCESS_CODE_HASH", raising=False)
    yield g
    sys.path.remove(str(SCRIPTS))
    monkeypatch.delenv("ACCESS_CODE_HASH", raising=False)


def test_generador_aleatorio_escribe_solo_el_hash(generador, monkeypatch, capsys, tmp_path) -> None:
    monkeypatch.setattr(sys, "argv", ["generar_codigo_acceso.py", "--aleatorio", "--escribir"])
    assert generador.main() == 0
    salida = capsys.readouterr().out
    codigo = re.search(r"no se vuelve a mostrar\): (\S+)", salida).group(1)
    assert re.fullmatch(r"[a-z]+-[a-z]+-[a-z]+-\d{3}", codigo)
    env = (tmp_path / ".env").read_text(encoding="utf-8")
    assert env.count("ACCESS_CODE_HASH=pbkdf2_sha256:") == 1 and codigo not in env
    assert compartido.verificar_codigo(codigo, env.split("ACCESS_CODE_HASH=", 1)[1].strip())
    assert "ACCESS_CODE_HASH=" not in salida  # al escribir en .env no se repite el hash por pantalla


def test_generador_sin_escribir_solo_imprime_la_linea(generador, monkeypatch, capsys, tmp_path) -> None:
    claves = iter(["un-codigo-largo-77", "un-codigo-largo-77"])
    monkeypatch.setattr(generador.getpass, "getpass", lambda *_: next(claves))
    monkeypatch.setattr(sys, "argv", ["generar_codigo_acceso.py"])
    assert generador.main() == 0
    salida = capsys.readouterr().out
    assert "ACCESS_CODE_HASH=pbkdf2_sha256:" in salida and "un-codigo-largo-77" not in salida
    assert not (tmp_path / ".env").exists()


@pytest.mark.parametrize("claves,fragmento", [(["corto", "corto"], "Demasiado corto"), (["un-codigo-largo-77", "otro-codigo-largo-88"], "No coinciden")])
def test_generador_rechaza_codigos_malos(generador, monkeypatch, capsys, tmp_path, claves, fragmento) -> None:
    it = iter(claves)
    monkeypatch.setattr(generador.getpass, "getpass", lambda *_: next(it))
    monkeypatch.setattr(sys, "argv", ["generar_codigo_acceso.py", "--escribir"])
    assert generador.main() == 1
    assert fragmento in capsys.readouterr().err
    assert not (tmp_path / ".env").exists()


def test_el_script_arranca_como_programa() -> None:
    r = subprocess.run([sys.executable, str(SCRIPTS / "generar_codigo_acceso.py"), "--help"], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0 and "--aleatorio" in r.stdout and "--escribir" in r.stdout


# ---------------------------------------------------------------- scripts de PowerShell
PS = {n: (SCRIPTS / n).read_text(encoding="utf-8-sig") for n in ("compartir.ps1", "parar_compartir.ps1")}


@pytest.mark.parametrize("nombre", list(PS))
def test_scripts_ps_llevan_bom_para_las_tildes_de_windows(nombre) -> None:
    assert (SCRIPTS / nombre).read_bytes().startswith(b"\xef\xbb\xbf")


@pytest.mark.skipif(sys.platform != "win32", reason="el analizador de PowerShell solo existe en Windows")
@pytest.mark.parametrize("nombre", list(PS))
def test_scripts_ps_tienen_sintaxis_correcta(nombre, tmp_path) -> None:
    comprobador = tmp_path / "parse.ps1"
    comprobador.write_text(
        '$e=$null;$t=$null;[void][System.Management.Automation.Language.Parser]::ParseFile($args[0],[ref]$t,[ref]$e);'
        'if($e){$e|%{Write-Output $_.Message};exit 1}', encoding="utf-8")
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(comprobador), str(SCRIPTS / nombre)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout


def test_compartir_ps1_cumple_lo_pedido() -> None:
    s = PS["compartir.ps1"]
    assert "Get-Command cloudflared" in s and "winget install --id Cloudflare.cloudflared" in s  # comprueba cloudflared y dice cómo instalarlo
    assert "$env:HOSTED = '1'" in s and "'--host', '127.0.0.1'" in s and "$Puerto = 8000" in s  # app en modo compartido, solo local
    assert "'tunnel'" in s and "http://localhost:$Puerto" in s and "trycloudflare" in s  # túnel rápido hacia el puerto 8000
    assert "ACCESS_CODE_HASH" in s  # no arranca sin código de acceso
    assert "compartir.log" in s and "-ForegroundColor Green" in s  # registro y enlace en grande
    assert "OPENROUTER_API_KEY" not in s  # el script nunca toca la clave


def test_parar_compartir_ps1_cierra_tunel_y_app() -> None:
    s = PS["parar_compartir.ps1"]
    assert "procesos.json" in s and "cloudflared" in s and "uvicorn" in s and "taskkill" in s


# ---------------------------------------------------------------- documentación y plantilla de entorno
@pytest.mark.parametrize("pieza", [
    "winget install --id Cloudflare.cloudflared", "generar_codigo_acceso.py --aleatorio --escribir", r".\scripts\compartir.ps1", r".\scripts\parar_compartir.ps1",
    "git clone", ".env", r"data\projects", r"`cache\`", "powercfg /change standby-timeout-ac 0", "hibernate-timeout-ac 0", "LIDACTION",
    "SHARED_BUDGET_EUR", "SESSION_HOURS", "ACCESS_CODE_HASH", "SHARED_EXAMPLES", "No subáis datos personales",
])
def test_la_documentacion_cubre_lo_pedido(pieza: str) -> None:
    assert pieza in DOC, pieza


def test_la_documentacion_no_apunta_a_nada_que_no_exista() -> None:
    for ruta in set(re.findall(r"(?:\.\\|\b)(scripts\\[\w.]+\.(?:ps1|py))", DOC)):
        assert (ROOT / ruta.replace("\\", "/")).exists(), ruta


def test_la_documentacion_dice_como_deshacer_los_ajustes_de_energia() -> None:
    assert re.search(r"standby-timeout-ac 30", DOC) and "LIDACTION 1" in DOC


def test_env_example_declara_las_variables_nuevas_con_valores_seguros() -> None:
    ejemplo = dict(l.split("=", 1) for l in (ROOT / ".env.example").read_text(encoding="utf-8").splitlines() if "=" in l and not l.startswith("#"))
    assert ejemplo["HOSTED"] == "0" and ejemplo["ACCESS_CODE_HASH"] == ""  # por defecto no se comparte y no hay código
    for k in ("SESSION_HOURS", "SHARED_BUDGET_EUR", "SHARED_EXAMPLES"):
        assert k in ejemplo and k in gs.DEFAULTS
    assert float(ejemplo["SHARED_BUDGET_EUR"]) == 1.0 and gs.DEFAULTS["SESSION_HOURS"] == "48"


def test_data_compartido_no_se_sube_al_repositorio() -> None:
    assert "data/compartido/" in (ROOT / ".gitignore").read_text(encoding="utf-8")


# ---------------------------------------------------------------- origen y cookie del túnel
def _scope(**cab: str) -> dict:
    return {"headers": [(k.replace("_", "-").encode(), v.encode()) for k, v in cab.items()], "client": ("127.0.0.1", 5)}


def test_el_origen_sale_de_las_cabeceras_del_tunel() -> None:
    assert origen(_scope(cf_connecting_ip="203.0.113.9")) == "203.0.113.9"
    assert origen(_scope(x_forwarded_for="198.51.100.7, 10.0.0.1")) == "198.51.100.7"
    assert origen(_scope()) == "127.0.0.1"


def test_cookie_ilegible_o_ajena_se_ignora() -> None:
    assert cookie_de(_scope(cookie="otra=1")) is None
    assert cookie_de(_scope(cookie="\x00;;==")) is None or True  # no debe lanzar
    assert cookie_de(_scope(cookie=f"{compartido.COOKIE}=abc.1.2")) == "abc.1.2"
