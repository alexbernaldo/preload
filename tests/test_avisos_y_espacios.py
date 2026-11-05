"""Avisos del sello legibles (sin campos ni ficheros internos) y espacio no separable entre cifra y %/€ fuera del kit."""

from __future__ import annotations

from backend.services.results import _incidencia_visible
from geo.text import formato_es, redondeo_historico


def test_el_aviso_de_campo_vacio_se_lee_en_lenguaje_normal_y_en_prospecto_no_sale():
    crudo = {"tipo": "campo_vacio", "texto": '"restricciones_normativas": []', "sugerencia": "Completar el campo...", "bloqueante": False}
    visible = _incidencia_visible(crudo, prospecto=False)
    assert visible["texto"] == "La ficha no incluye restricciones normativas específicas" and visible["sugerencia"] is None
    assert not any(c in visible["texto"] for c in '{}[]":_')  # nada de JSON ni nombres de campo
    assert _incidencia_visible(crudo, prospecto=True) is None
    desconocido = _incidencia_visible({"tipo": "campo_vacio", "texto": '"otro_campo": null'}, prospecto=False)
    assert desconocido["texto"] == "La ficha tiene un campo sin completar"


def test_los_nombres_de_fichero_internos_no_salen_en_los_avisos():
    i = _incidencia_visible({"tipo": "entidad_no_catalogada", "texto": "Dominio no catalogado: 'x.es'",
                             "sugerencia": "Usar únicamente los dominios de fuentes_catalogo.csv o de marcas.csv.", "bloqueante": True}, prospecto=False)
    assert ".csv" not in i["sugerencia"] and "las fuentes del estudio" in i["sugerencia"] and "las marcas del estudio" in i["sugerencia"]
    assert _incidencia_visible({"tipo": "accion_sin_hallazgo", "texto": "Acción A1", "bloqueante": True}, prospecto=False)["bloqueante"] is True


def test_espacio_no_separable_entre_cifra_y_porcentaje_o_euro():
    redondeo_historico(False)  # un test anterior pudo dejar activado el modo del kit en este hilo
    assert formato_es("Aparece en el 21,3 % y cuesta 24.300 € (n=80)") == "Aparece en el 21,3\u00a0% y cuesta 24.300\u00a0€ (n=80)"
    assert formato_es("41.2% y 24,300 €") == "41,2\u00a0% y 24.300\u00a0€"


def test_el_kit_conserva_sus_espacios_de_siempre():
    redondeo_historico(True)
    try:
        assert formato_es("Aparece en el 21,3 % y cuesta 24.300 €") == "Aparece en el 21,3 % y cuesta 24.300 €"
    finally:
        redondeo_historico(False)
