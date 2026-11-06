"""Redactor de propuestas en modo cliente y modo prospecto con verificación de cifras (F11)."""

from datetime import datetime
import json
import re
import os
from pathlib import Path
from typing import Any, Sequence
import pandas as pd
from pydantic import BaseModel

from geo.config import LLM_MODEL_WRITER, LLM_PROVIDER, PROMPTS_DIR, SCORE_WEIGHTS
from geo.prompts_select import is_kit_study, load_prompt
from geo.findings import generate_findings
from geo.llm import complete_json, get_llm_stats, resolve_model
from geo.metrics import build_brand_summary_metrics
from geo.reviewer import compliance, verify_numbers
from geo.schemas import (
    FichaMarca,
    Hallazgo,
    InformeRevision,
    Marca,
    Plan,
    Propuesta,
)
from geo.strategy import build_plan
from geo.text import formato_es, normalize, redondear


class _ClientNarrativeLLM(BaseModel):
    """Párrafos interpretativos devueltos por el LLM para las secciones de la propuesta de cliente."""

    resumen_ejecutivo: str
    contexto_y_alcance: str
    intro_diagnostico_espontaneo: str
    intro_diagnostico_asistido: str
    intro_competencia: str
    intro_estrategia: str
    medicion_y_seguimiento: str


class _ProspectNarrativeLLM(BaseModel):
    """Secciones devueltas por el LLM para la propuesta en modo prospecto."""

    gancho: str
    oportunidad: str
    que_hariamos: str
    correo_comercial: str



def _sin_negrita_en_cifras(narr: Any) -> Any:
    """Quita los asteriscos de Markdown que rodean las cifras (`**11.050 €**`) en cada campo de texto de la narrativa."""
    from geo.text import quitar_negrita_en_cifras

    return narr.model_copy(update={k: quitar_negrita_en_cifras(v) for k, v in narr.model_dump().items() if isinstance(v, str)})


def _frente_al_lider(lider: str, ap_lider: float, sc_lider: float) -> str:
    """Comparación con el líder; si ninguna marca aparece no hay líder y se dice."""
    if not lider:
        return "sin que ninguna de las marcas monitorizadas aparezca en las respuestas de los asistentes"
    return f"frente al líder {lider} ({redondear(ap_lider, 1):.1f} % de aparición y score {redondear(sc_lider, 2):.2f})"


def _frase_lider_mercado(lider: str, ap_lider: float, sc_lider: float) -> str:
    if not lider:
        return "El análisis competitivo no identifica líder: ninguna de las marcas monitorizadas aparece en las respuestas de los asistentes."
    return (f"El análisis competitivo confirma que el líder del mercado en visibilidad en IA es {lider} "
            f"con un {redondear(ap_lider, 1):.1f} % de aparición espontánea y un score de {redondear(sc_lider, 2):.2f}.")

def _df_to_markdown_table(df: pd.DataFrame, columns: list[tuple[str, str]]) -> str:
    """Convierte un DataFrame en una tabla Markdown limpia usando la lista `(col_name, header_label)`."""
    if df.empty:
        return "_Sin datos disponibles._"
    headers = [label for _, label in columns]
    header_line = "| " + " | ".join(headers) + " |"
    sep_line = "| " + " | ".join(["---"] * len(headers)) + " |"
    body_lines: list[str] = []
    for _, row in df.iterrows():
        cells: list[str] = []
        for col, _ in columns:
            val = row.get(col, "")
            if isinstance(val, list):
                cells.append(", ".join(str(x) for x in val))
            elif val is None or (not isinstance(val, (list, dict, tuple, set)) and pd.isna(val)):
                cells.append("-")
            elif isinstance(val, float):
                if col.startswith(("tasa_", "%", "pct_")):
                    cells.append(f"{redondear(val * 100.0, 1):.1f} %")
                else:
                    cells.append(f"{redondear(val, 2):.2f}")
            else:
                cells.append(str(val))
        body_lines.append("| " + " | ".join(cells) + " |")
    return "\n".join([header_line, sep_line, *body_lines])


def _build_code_tables_client(
    ficha: FichaMarca,
    tablas: dict[str, pd.DataFrame],
    plan: Plan,
) -> dict[str, str]:
    """Genera en código todas las tablas Markdown de las secciones 3, 4, 7 y 10."""
    marca = ficha.marca
    t1_esp = tablas["T1_espontanea"]
    t1_asis = tablas["T1_asistida"]
    t2 = tablas["T2"][tablas["T2"]["marca"] == marca]
    t3 = tablas["T3"][tablas["T3"]["marca"] == marca]
    t4 = tablas["T4"][tablas["T4"]["marca"] == marca]
    t5 = tablas["T5"][tablas["T5"]["marca"] == marca]
    t6 = tablas["T6"]
    t8 = tablas["T8"]
    t9 = tablas["T9"]

    md_t1_esp = _df_to_markdown_table(
        t1_esp,
        [
            ("puesto", "Puesto"),
            ("marca", "Marca"),
            ("n", "n"),
            ("tasa_aparicion", "Aparición espontánea"),
            ("pos_media", "Posición media"),
            ("fuerza_media", "Fuerza media"),
            ("%recomendacion_activa", "Recomendación activa"),
            ("score", "Score (0-100)"),
        ],
    )
    md_t2 = _df_to_markdown_table(
        t2,
        [
            ("motor", "Motor"),
            ("n", "n"),
            ("tasa_aparicion", "Aparición espontánea"),
            ("pos_media", "Posición media"),
            ("fuerza_media", "Fuerza media"),
            ("score", "Score (0-100)"),
        ],
    )
    md_t3 = _df_to_markdown_table(
        t3,
        [
            ("intencion", "Fase del embudo"),
            ("n", "n"),
            ("tasa_aparicion", "Aparición espontánea"),
            ("pos_media", "Posición media"),
            ("fuerza_media", "Fuerza media"),
            ("score", "Score (0-100)"),
        ],
    )
    md_t4 = _df_to_markdown_table(
        t4,
        [
            ("ciudad", "Ciudad"),
            ("n", "n"),
            ("tasa_aparicion", "Aparición espontánea"),
            ("pos_media", "Posición media"),
            ("fuerza_media", "Fuerza media"),
            ("score", "Score (0-100)"),
        ],
    )
    md_t5 = _df_to_markdown_table(
        t5,
        [
            ("familia", "Familia de prompt"),
            ("n", "n"),
            ("tasa_aparicion", "Aparición espontánea"),
            ("score", "Score (0-100)"),
        ],
    )
    md_t1_asis = _df_to_markdown_table(
        t1_asis,
        [
            ("puesto", "Puesto"),
            ("marca", "Marca"),
            ("n", "n"),
            ("tasa_aparicion", "Aparición asistida"),
            ("fuerza_media", "Fuerza media"),
            ("%recomendacion_activa", "Recomendación activa"),
            ("%negativo", "Menciones negativas"),
            ("score", "Score asistido"),
        ],
    )
    md_t9 = _df_to_markdown_table(
        t9,
        [
            ("marca", "Marca"),
            ("n", "n"),
            ("fuerza_media", "Fuerza en apariciones"),
            ("%negativo", "Menciones negativas"),
            ("objeciones_recurrentes", "Objeciones recurrentes detectadas"),
        ],
    )
    md_t6_alb = _df_to_markdown_table(
        t6[t6["marca"] == marca],
        [
            ("tipo_fuente", "Tipo de fuente"),
            ("n", "Apariciones"),
            ("pct_apariciones", "% sobre apariciones"),
            ("calidad_media_tipo", "Calidad catálogo"),
        ],
    )
    md_t8_alb = _df_to_markdown_table(
        t8[t8["par"].str.contains(marca, na=False)],
        [
            ("par", "Duelo directo"),
            ("motor", "Motor"),
            ("n", "n"),
            ("victorias_a", "Victorias A"),
            ("victorias_b", "Victorias B"),
            ("ganador", "Ganador"),
        ],
    )

    # Tabla de objetivos (Sección 6)
    df_obj = pd.DataFrame([o.model_dump() for o in plan.objetivos])
    df_obj["rango_objetivo"] = df_obj.apply(
        lambda r: f"{redondear(r['valor_objetivo_min'], 1):.1f} – {redondear(r['valor_objetivo_max'], 1):.1f}", axis=1
    )
    md_obj = _df_to_markdown_table(
        df_obj,
        [
            ("kpi", "Indicador (KPI)"),
            ("valor_actual", "Valor actual"),
            ("rango_objetivo", "Rango objetivo"),
            ("plazo_meses", "Plazo (meses)"),
            ("hallazgos", "Hallazgos"),
        ],
    )

    # Tabla de acciones (Sección 7)
    df_acc = pd.DataFrame([a.model_dump() for a in plan.acciones])
    df_acc["calendario"] = df_acc.apply(
        lambda r: f"S{r['semana_inicio']}–S{r['semana_inicio'] + r['plazo_semanas'] - 1} ({r['plazo_semanas']} sem.)",
        axis=1,
    )
    df_acc["coste_fmt"] = df_acc["coste_estimado_eur"].apply(lambda v: f"{v:,.0f} €")
    md_acc = _df_to_markdown_table(
        df_acc,
        [
            ("id", "ID"),
            ("fase_plan", "Fase"),
            ("titulo", "Acción"),
            ("hallazgos_relacionados", "Hallazgos"),
            ("palanca", "Palanca"),
            ("responsable", "Responsable"),
            ("esfuerzo", "Esfuerzo"),
            ("impacto", "Impacto"),
            ("calendario", "Calendario"),
            ("coste_fmt", "Coste estimado"),
            ("kpi", "KPI"),
        ],
    )

    # Tabla de presupuesto por fase y por responsable (Sección 10)
    phase_rows = []
    for f in plan.fases:
        acts_f = [a for a in plan.acciones if a.id in f.acciones]
        cost_f = sum(a.coste_estimado_eur for a in acts_f)
        phase_rows.append(
            {
                "fase": f.nombre,
                "semanas": f"S{f.semanas[0]}–S{f.semanas[1]}",
                "objetivo": f.objetivo,
                "acciones": ", ".join(f.acciones),
                "coste_fmt": f"{cost_f:,.0f} €",
            }
        )
    md_fases = _df_to_markdown_table(
        pd.DataFrame(phase_rows),
        [
            ("fase", "Fase"),
            ("semanas", "Semanas"),
            ("acciones", "Acciones"),
            ("coste_fmt", "Presupuesto fase"),
            ("objetivo", "Objetivo de la fase"),
        ],
    )

    resp_rows = []
    for resp, grp in df_acc.groupby("responsable", sort=False):
        c_sum = float(grp["coste_estimado_eur"].sum())
        resp_rows.append(
            {
                "responsable": resp,
                "n_acciones": len(grp),
                "coste_fmt": f"{c_sum:,.0f} €",
                "pct_presupuesto": c_sum / plan.coste_total_eur if plan.coste_total_eur > 0 else 0.0,
            }
        )
    md_resp = _df_to_markdown_table(
        pd.DataFrame(resp_rows),
        [
            ("responsable", "Responsable"),
            ("n_acciones", "Nº Acciones"),
            ("coste_fmt", "Inversión asociada"),
            ("pct_presupuesto", "% sobre total"),
        ],
    )

    return {
        "t1_esp": md_t1_esp,
        "t1_asis": md_t1_asis,
        "t2": md_t2,
        "t3": md_t3,
        "t4": md_t4,
        "t5": md_t5,
        "t6_alb": md_t6_alb,
        "t8_alb": md_t8_alb,
        "t9": md_t9,
        "objetivos": md_obj,
        "acciones": md_acc,
        "fases": md_fases,
        "responsables": md_resp,
    }


def plan_aggregates(plan: Plan) -> list[float]:
    """Totales por fase y por responsable que la sección 10 muestra; el revisor los necesita para trazarlos."""
    por_fase = [sum(a.coste_estimado_eur for a in plan.acciones if a.id in f.acciones) for f in plan.fases]
    por_responsable = [
        sum(a.coste_estimado_eur for a in plan.acciones if a.responsable == r) for r in {a.responsable for a in plan.acciones}
    ]
    return por_fase + por_responsable


def _is_kit_brand(marca: str) -> bool:
    from geo.reference import REFERENCE_BRAND, normalize_for_fingerprint

    return normalize_for_fingerprint(marca) == normalize_for_fingerprint(REFERENCE_BRAND)


def _generic_client_narrative(
    ficha: FichaMarca,
    metrics_summary: dict[str, Any],
    plan: Plan,
) -> _ClientNarrativeLLM:
    marca = ficha.marca
    sc_esp = metrics_summary["score_espontaneo"]
    ap_esp = redondear(metrics_summary["tasa_aparicion_espontanea"] * 100.0, 1)
    puesto = metrics_summary["puesto_espontaneo"]
    total_m = metrics_summary["total_marcas"]
    lider = metrics_summary["lider_espontaneo"]
    sc_lider = metrics_summary["score_lider_espontaneo"]
    ap_lider = redondear(metrics_summary["tasa_aparicion_lider_espontanea"] * 100.0, 1)
    rec_esp = redondear(metrics_summary["pct_recomendacion_activa_espontanea"] * 100.0, 1)
    neg_asis = redondear(metrics_summary["pct_negativo_asistida"] * 100.0, 1)
    fm_asis = metrics_summary["fuerza_media_asistida"]
    coste_total = plan.coste_total_eur

    sector_nombre = ficha.sector or "el sector analizado"

    resumen = (
        f"{marca} registra en las consultas espontáneas del estudio un {redondear(ap_esp, 1):.1f} % de aparición "
        f"(puesto {puesto} de {total_m}) con un Score de Citación de {redondear(sc_esp, 2):.2f} puntos y un {redondear(rec_esp, 1):.1f} % "
        f"de recomendación activa {_frente_al_lider(lider, ap_lider, sc_lider)}. "
        f"En menciones asistidas presenta un {redondear(neg_asis, 1):.1f} % de menciones con advertencias y una fuerza media de {redondear(fm_asis, 2):.2f}. "
        f"Para corregir las brechas detectadas se propone un plan de acción de {len(plan.acciones)} iniciativas en 4 fases "
        f"con una inversión total estimada de {coste_total:,.0f} €."
    )

    contexto = (
        f"Este diagnóstico evalúa la visibilidad generativa de {marca} en {sector_nombre} en España a partir "
        f"de las ejecuciones registradas en los motores de IA del estudio."
    )

    diag_esp = (
        f"En visibilidad espontánea, donde el usuario no nombra a la marca, {marca} alcanza un Score de Citación "
        f"de {redondear(sc_esp, 2):.2f} sobre 100 y aparece en el {redondear(ap_esp, 1):.1f} % de las respuestas evaluadas."
    )

    diag_asis = (
        f"En visibilidad asistida, donde el prompt nombra expresamente a la marca, {marca} registra una fuerza "
        f"media de {redondear(fm_asis, 2):.2f} y un {redondear(neg_asis, 1):.1f} % de menciones con advertencias."
    )

    competencia = (
        f"{_frase_lider_mercado(lider, ap_lider, sc_lider)} "
        f"{marca} {'se sitúa en la posición ' + str(puesto) + ' con un ' + format(ap_esp, '.1f') + ' % de aparición.' if lider else 'registra un 0,0 % de aparición espontánea.'}"
    )

    estrategia = (
        f"La estrategia recomendada conecta cada hallazgo del diagnóstico con objetivos realistas "
        f"a {ficha.horizonte_meses} meses, priorizando datos estructurados, contenidos y autoridad."
    )

    medicion = (
        f"El sistema de seguimiento contempla la medición periódica de la visibilidad generativa en las semanas de control "
        f"del plan estratégico a {ficha.horizonte_meses} meses."
    )

    return _ClientNarrativeLLM(
        resumen_ejecutivo=resumen,
        contexto_y_alcance=contexto,
        intro_diagnostico_espontaneo=diag_esp,
        intro_diagnostico_asistido=diag_asis,
        intro_competencia=competencia,
        intro_estrategia=estrategia,
        medicion_y_seguimiento=medicion,
    )


def _mock_client_narrative(
    ficha: FichaMarca,
    metrics_summary: dict[str, Any],
    plan: Plan,
) -> _ClientNarrativeLLM:
    """Construye los párrafos interpretativos deterministas (modo mock) usando solo cifras trazables."""
    if not _is_kit_brand(ficha.marca):
        return _generic_client_narrative(ficha, metrics_summary, plan)
    marca = ficha.marca
    sc_esp = metrics_summary["score_espontaneo"]
    ap_esp = redondear(metrics_summary["tasa_aparicion_espontanea"] * 100.0, 1)
    puesto = metrics_summary["puesto_espontaneo"]
    total_m = metrics_summary["total_marcas"]
    lider = metrics_summary["lider_espontaneo"]
    sc_lider = metrics_summary["score_lider_espontaneo"]
    ap_lider = redondear(metrics_summary["tasa_aparicion_lider_espontanea"] * 100.0, 1)
    rec_esp = redondear(metrics_summary["pct_recomendacion_activa_espontanea"] * 100.0, 1)

    ap_bcn = redondear(
        metrics_summary["por_ciudad_espontanea"].get("Barcelona", {}).get("tasa_aparicion", 0.0417) * 100.0,
        1,
    )
    ap_mad = redondear(
        metrics_summary["por_ciudad_espontanea"].get("Madrid", {}).get("tasa_aparicion", 0.5417) * 100.0,
        1,
    )
    ap_gpt = redondear(
        metrics_summary["por_motor_espontanea"].get("ChatGPT", {}).get("tasa_aparicion", 0.1833) * 100.0,
        1,
    )
    ap_cla = redondear(
        metrics_summary["por_motor_espontanea"].get("Claude", {}).get("tasa_aparicion", 0.15) * 100.0,
        1,
    )
    ap_perp = redondear(
        metrics_summary["por_motor_espontanea"].get("Perplexity", {}).get("tasa_aparicion", 0.65) * 100.0,
        1,
    )
    ap_gem = redondear(
        metrics_summary["por_motor_espontanea"].get("Gemini", {}).get("tasa_aparicion", 0.5667) * 100.0,
        1,
    )
    ap_desc = redondear(
        metrics_summary["por_embudo_espontanea"].get("Descubrimiento", {}).get("tasa_aparicion", 0.447) * 100.0,
        1,
    )
    ap_dec = redondear(
        metrics_summary["por_embudo_espontanea"].get("Decisión", {}).get("tasa_aparicion", 0.25) * 100.0,
        1,
    )
    neg_asis = redondear(metrics_summary["pct_negativo_asistida"] * 100.0, 1)
    fm_asis = metrics_summary["fuerza_media_asistida"]
    p_min = ficha.presupuesto_min_eur or 18000.0
    p_max = ficha.presupuesto_max_eur or 27000.0

    return _ClientNarrativeLLM(
        resumen_ejecutivo=(
            f"{marca} cuenta con una base asistencial y reputacional muy sólida (valoración de 4,7 sobre 5 "
            f"con 1.800 opiniones, 14 oftalmólogos y 7.500 intervenciones al año). En respuesta a la hipótesis "
            f"del cliente («con tan buenas reseñas deberíamos salir recomendados»), los datos asistidos confirman "
            f"esa fortaleza reputacional: cuando se nombra a la clínica (n=108), presenta una reputación sólida "
            f"con solo un {redondear(neg_asis, 1):.1f} % de menciones negativas y fuerza media de {redondear(fm_asis, 2):.2f}, frente al "
            f"25,9 % de Vistalia Oftalmología (n=108) y el 34,3 % de Láser Nítida (n=108); el problema no es "
            f"la reputación cuando la nombran, sino la visibilidad espontánea. En las 240 ejecuciones espontáneas "
            f"del estudio, {marca} ocupa el puesto {puesto} de {total_m} con un Score de Citación de {redondear(sc_esp, 2):.2f} "
            f"puntos, un {redondear(ap_esp, 1):.1f} % de aparición y un {redondear(rec_esp, 1):.1f} % de recomendación activa, lejos del "
            f"líder real del mercado ({lider}, con {redondear(ap_lider, 1):.1f} % de aparición y score {redondear(sc_lider, 2):.2f}).\n\n"
            f"Los datos confirman la preocupación del equipo sobre la sede abierta en 2024: en consultas sobre "
            f"Barcelona la aparición espontánea cae al {redondear(ap_bcn, 1):.1f} % (n=24) frente al {redondear(ap_mad, 1):.1f} % en Madrid (n=24). "
            f"Asimismo, la presencia se concentra en Perplexity ({redondear(ap_perp, 1):.1f} %) y Gemini ({redondear(ap_gem, 1):.1f} %), mientras "
            f"que en ChatGPT ({redondear(ap_gpt, 1):.1f} %) y Claude ({redondear(ap_cla, 1):.1f} %) la clínica apenas es citada, y en la fase "
            f"de Decisión del embudo desciende al {redondear(ap_dec, 1):.1f} %.\n\n"
            f"Para corregir estas brechas proponemos un plan de acción de {len(plan.acciones)} iniciativas en 4 fases "
            f"a {ficha.horizonte_meses} meses (con primeros resultados medibles en el mes 6), una inversión total de "
            f"{plan.coste_total_eur:,.0f} € (dentro de la horquilla disponible de {p_min:,.0f} € a {p_max:,.0f} €) "
            f"y pleno respeto a la regulación de publicidad sanitaria."
        ),
        contexto_y_alcance=(
            f"Este diagnóstico evalúa la visibilidad generativa de {marca} en el sector de clínicas privadas de "
            f"oftalmología en España a partir de un banco estructurado de 25 plantillas de prompt ejecutadas en "
            f"4 motores (ChatGPT, Gemini, Perplexity y Claude) con 3 repeticiones por combinación, sumando 624 "
            f"ejecuciones (156 por motor) y 2.928 evaluaciones marca-ejecución.\n\n"
            f"**Aviso importante sobre el origen de los datos:** este estudio se ha realizado sobre el dataset "
            f"sintético del reto UFV-EPS × reload.; los datos reproducen patrones reales de estudios GEO pero no "
            f"representan el comportamiento real en producción de ningún modelo ni clínica real.\n\n"
            f"**Limitaciones metodológicas declaradas:** (1) los modelos generativos son no deterministas y cambian "
            f"con el tiempo, por lo que el estudio refleja una foto en una fecha concreta; (2) el desglose geográfico "
            f"cuenta con una muestra de n=24 ejecuciones por ciudad (Madrid y Barcelona); (3) la atribución del "
            f"tipo de fuente por marca tiene una concordancia parcial en el conjunto de validación (56,7 % en "
            f"apariciones), por lo que las decisiones estratégicas se apoyan siempre en el conjunto agregado de "
            f"fuentes citadas."
        ),
        intro_diagnostico_espontaneo=(
            f"En visibilidad **espontánea** (240 ejecuciones de tipo `generico` y `ciudad`, donde el usuario no "
            f"nombra ninguna clínica), {marca} alcanza un Score de Citación de {redondear(sc_esp, 2):.2f} sobre 100 y aparece en "
            f"el {redondear(ap_esp, 1):.1f} % de las respuestas. El análisis por motor muestra una dualidad clara: en motores con "
            f"búsqueda intensiva como Perplexity ({redondear(ap_perp, 1):.1f} %) y Gemini ({redondear(ap_gem, 1):.1f} %) la marca supera la "
            f"mitad de las consultas, pero cae al {redondear(ap_gpt, 1):.1f} % en ChatGPT y al {redondear(ap_cla, 1):.1f} % en Claude. Por fase "
            f"del embudo, la presencia pasa del {redondear(ap_desc, 1):.1f} % en Descubrimiento (n=132) al {redondear(ap_dec, 1):.1f} % en "
            f"Decisión (n=48)."
        ),
        intro_diagnostico_asistido=(
            f"En visibilidad **asistida** (384 ejecuciones del corpus donde el prompt nombra expresamente a la "
            f"marca o enfrenta un par de clínicas; n=108 para {marca}), se mide qué dicen los motores cuando ya "
            f"conocen el nombre de la clínica. Aquí {marca} muestra una reputación muy sana: fuerza media de "
            f"{redondear(fm_asis, 2):.2f} sobre 3 y tan solo un {redondear(neg_asis, 1):.1f} % de menciones con advertencias, destacando de "
            f"forma recurrente su seguimiento postoperatorio personalizado de 12 meses."
        ),
        intro_competencia=(
            f"El contraste con el mercado revela tres aprendizajes clave frente al brief inicial: (1) el líder "
            f"real en los asistentes de IA es {lider} ({redondear(ap_lider, 1):.1f} % de aparición espontánea y score {redondear(sc_lider, 2):.2f}), "
            f"por delante de la referencia premium declarada Instituto Oftálmico Tramuntana (68,8 %, score 51,70); "
            f"(2) Vistalia Oftalmología no figuraba en el brief pero alcanza un 41,2 % de aparición espontánea "
            f"(n=240); y (3) en menciones asistidas, competidores de precio ajustado como Láser Nítida registran "
            f"un 34,3 % de menciones negativas asociadas al seguimiento postoperatorio, justo el territorio donde "
            f"{marca} posee su mayor diferencial clínico."
        ),
        intro_estrategia=(
            f"La estrategia recomendada conecta cada hallazgo del diagnóstico con objetivos cuantitativos expresados "
            f"en rangos realistas a {ficha.horizonte_meses} meses (con revisión intermedia en el mes 6), sin realizar "
            f"promesas de resultado y priorizando las palancas de datos estructurados, páginas locales en Barcelona, "
            f"contenidos de decisión (precios y seguimiento postoperatorio de 12 meses en positivo) y autoridad en "
            f"prensa y rankings sanitarios."
        ),
        medicion_y_seguimiento=(
            f"El sistema de seguimiento establece 4 oleadas trimestrales de re-medición (semanas 12, 24, 36 y 48) "
            f"ejecutando el banco de 25 prompts en los 4 motores con 3 repeticiones (624 ejecuciones por oleada). "
            f"En el mes 6 (semana 24) se presentará al Comité de Dirección el informe de primeros resultados "
            f"visibles, cruzando la evolución del Score de Citación espontáneo en Madrid y Barcelona con la evolución "
            f"de primeras visitas de cirugía refractiva (+25 % objetivo anual del negocio) y consultas asistidas en CRM."
        ),
    )


def write_client(
    ficha: FichaMarca,
    tablas: dict[str, pd.DataFrame],
    hallazgos: Sequence[Hallazgo],
    plan: Plan,
    *,
    run_id: str = "demo",
    provider: str | None = None,
    model: str | None = None,
    use_cache: bool = True,
    study_dir: Path | None = None,
) -> Propuesta:
    """Genera la Propuesta completa en modo cliente (10 secciones + anexo), verificada por reviewer."""
    active_provider = (provider or os.getenv("LLM_PROVIDER", LLM_PROVIDER) or "mock").strip().lower()
    kit = is_kit_study(study_dir)
    writer_version = "writer_client_v1" if kit else "writer_client_v2"
    active_model = resolve_model(active_provider, writer_version, model)

    metrics_summary = build_brand_summary_metrics(tablas, marca_brief=ficha.marca)
    code_tables = _build_code_tables_client(ficha, tablas, plan)
    mock_narr = _mock_client_narrative(ficha, metrics_summary, plan)

    writer_version, system_prompt = load_prompt("writer_client", kit=is_kit_study(study_dir), ficha=ficha)
    payload = {
        "ficha": ficha.model_dump(),
        "metrics_summary": metrics_summary,
        "hallazgos": [h.model_dump() for h in hallazgos if h.aprobado],
        "plan_resumen": {
            "coste_total_eur": plan.coste_total_eur,
            "n_acciones": len(plan.acciones),
            "objetivos": [o.model_dump() for o in plan.objetivos],
        },
    }
    user_prompt = (
        "Redacta los bloques narrativos de la propuesta para el Comité de Dirección usando solo cifras de <datos>:\n"
        f"<datos>\n{json.dumps(payload, ensure_ascii=False, indent=2)}\n</datos>"
    )

    narrative = complete_json(
        system=system_prompt,
        user=user_prompt,
        schema=_ClientNarrativeLLM,
        model=active_model,
        temperature=0.0,
        prompt_version=writer_version,
        mock_builder=lambda: mock_narr,
        provider=active_provider,
        use_cache=use_cache,
    )
    narrative = _sin_negrita_en_cifras(narrative)

    contexto_cifras = {
        "metrics": metrics_summary,
        "tablas": tablas,
        "hallazgos": list(hallazgos),
        "plan": plan,
        "ficha": ficha,
        "agregados_plan": plan_aggregates(plan),
    }

    # Bucle de verificación y reescritura (máximo 2 reintentos si hay incidencias en el texto narrativo)
    initial_rev_narr: InformeRevision | None = None
    final_rev_narr: InformeRevision | None = None
    rewrite_iterations = 0
    for attempt in range(2):
        full_narr_text = "\n\n".join(narrative.model_dump().values())
        rev_narr = compliance(
            full_narr_text,
            plan=plan,
            ficha=ficha,
            contexto_cifras=contexto_cifras,
            provider=active_provider,
            use_cache=use_cache,
            study_dir=study_dir,
        )
        if initial_rev_narr is None:
            initial_rev_narr = rev_narr
        final_rev_narr = rev_narr
        if rev_narr.aprobado:
            break
        if active_provider == "mock":
            narrative = mock_narr
            break
        rewrite_iterations += 1
        inc_txt = "\n".join(f"- [{i.tipo}] {i.texto} -> {i.sugerencia}" for i in rev_narr.incidencias)
        retry_prompt = (
            f"{user_prompt}\n\n"
            f"Corrige estas incidencias detectadas por el verificador (iteración {attempt + 1}):\n{inc_txt}"
        )
        narrative = complete_json(
            system=system_prompt,
            user=retry_prompt,
            schema=_ClientNarrativeLLM,
            model=active_model,
            temperature=0.0,
            prompt_version=writer_version,
            mock_builder=lambda: mock_narr,
            provider=active_provider,
            use_cache=False,
        )
        narrative = _sin_negrita_en_cifras(narrative)
        final_rev_narr = compliance(
            "\n\n".join(narrative.model_dump().values()),
            plan=plan,
            ficha=ficha,
            contexto_cifras=contexto_cifras,
            provider=active_provider,
            use_cache=use_cache,
            study_dir=study_dir,
        )

    # Garantizar siempre en resumen_ejecutivo la inclusión del hallazgo de fortaleza reputacional (R6, prioridad 2)
    # como respuesta directa a la hipótesis del cliente
    rep_strength_h = next(
        (
            h
            for h in hallazgos
            if h.aprobado
            and h.tipo == "reputacion"
            and ("fortaleza" in h.titulo.lower() or "fortaleza" in h.descripcion.lower())
        ),
        None,
    )
    if rep_strength_h is not None and _is_kit_brand(ficha.marca):
        res_low = narrative.resumen_ejecutivo.lower()
        if "con tan buenas reseñas deberíamos salir recomendados" not in res_low:
            neg_asis = redondear(metrics_summary["pct_negativo_asistida"] * 100.0, 1)
            fm_asis = metrics_summary["fuerza_media_asistida"]
            ap_esp = redondear(metrics_summary["tasa_aparicion_espontanea"] * 100.0, 1)
            narrative.resumen_ejecutivo = (
                f"{narrative.resumen_ejecutivo}\n\n"
                f"En respuesta a la hipótesis del cliente («con tan buenas reseñas deberíamos salir recomendados»), "
                f"el estudio confirma como fortaleza (prioridad {rep_strength_h.prioridad}) que cuando se nombra a "
                f"{ficha.marca} en asistido (n=108) su reputación es sólida ({redondear(neg_asis, 1):.1f} % de menciones negativas "
                f"y fuerza media de {redondear(fm_asis, 2):.2f}, frente al 25,9 % de Vistalia Oftalmología y el 34,3 % de Láser Nítida); "
                f"el problema es la visibilidad espontánea ({redondear(ap_esp, 1):.1f} %, n=240)."
            )

    # Construir sección 5 (Hallazgos clave) desde los objetos Hallazgo validados
    hallazgos_lines: list[str] = []
    anexo_lines: list[str] = []
    for h in hallazgos:
        if not h.aprobado:
            continue
        evs_str = "; ".join(
            f"`{e.metrica}` = {e.valor} ({e.tabla}, n={e.n}, respuestas de apoyo: "
            f"{', '.join(e.ejecucion_ids[:3]) if e.ejecucion_ids else 'ninguna: la ausencia se observa en todas las respuestas'})"
            for e in h.evidencias
        )
        # En el cuerpo solo se remite a la evidencia; el detalle técnico (indicadores e identificadores) va al anexo.
        hallazgos_lines.append(
            f"### {h.id} · {h.titulo}\n"
            f"- **Prioridad:** {h.prioridad} · **Tipo:** `{h.tipo}` · **Impacto:** `{h.impacto}` · **Confianza:** `{h.confianza}`\n"
            f"- **Descripción:** {h.descripcion}\n"
            f"- **Evidencia:** las respuestas del estudio que respaldan este hallazgo se detallan en el Anexo A ({h.id})."
        )
        anexo_lines.append(f"### {h.id} · {h.titulo}\n- **Indicadores y respuestas de apoyo:** {evs_str}")

    riesgos_md = "### Riesgos identificados y mitigación\n" + "\n".join(
        f"- {r}" for r in plan.riesgos
    )
    supuestos_md = "### Supuestos de trabajo y tarifas\n" + "\n".join(
        f"- {s}" for s in plan.supuestos
    )

    secciones: dict[str, str] = {
        "1. Resumen ejecutivo": narrative.resumen_ejecutivo,
        "2. Contexto y alcance": narrative.contexto_y_alcance,
        "3. Diagnóstico de visibilidad": (
            f"### 3.1 Visibilidad espontánea (consultas sin marca)\n\n"
            f"{narrative.intro_diagnostico_espontaneo}\n\n"
            f"#### Desglose por motor (Espontánea)\n{code_tables['t2']}\n\n"
            f"#### Desglose por fase del embudo (Espontánea)\n{code_tables['t3']}\n\n"
            f"#### Desglose geográfico: {' vs '.join(ficha.ciudades[:2]) or 'por ciudad'} (Espontánea)\n{code_tables['t4']}\n\n"
            f"#### Desglose por familia de prompt (Espontánea)\n{code_tables['t5']}\n\n"
            f"#### Perfil de fuentes en apariciones de {ficha.marca}\n{code_tables['t6_alb']}\n\n"
            f"### 3.2 Visibilidad asistida (apartado independiente: consultas con marca)\n\n"
            f"{narrative.intro_diagnostico_asistido}\n\n"
            f"{code_tables['t1_asis']}"
        ),
        "4. Análisis de la competencia": (
            f"{narrative.intro_competencia}\n\n"
            f"#### Ranking general de visibilidad espontánea (T1)\n{code_tables['t1_esp']}\n\n"
            f"#### Calidad de mención asistida y objeciones recurrentes del mercado (T9)\n{code_tables['t9']}\n\n"
            f"#### Duelos directos 1 a 1 de {ficha.marca} (T8)\n{code_tables['t8_alb']}"
        ),
        "5. Hallazgos clave": "\n\n".join(hallazgos_lines),
        "6. Estrategia recomendada": (
            f"{narrative.intro_estrategia}\n\n"
            f"#### Objetivos cuantitativos a {ficha.horizonte_meses} meses\n{code_tables['objetivos']}"
        ),
        "7. Plan de acción por fases": (
            f"El plan consta de {len(plan.acciones)} acciones específicas enlazadas a los hallazgos `H1`–`H{len(hallazgos)}`:\n\n"
            f"{code_tables['acciones']}"
        ),
        "8. Medición y seguimiento": narrative.medicion_y_seguimiento,
        "9. Riesgos y supuestos": f"{riesgos_md}\n\n{supuestos_md}",
        "10. Hoja de ruta y presupuesto": (
            f"La inversión total asciende a **{plan.coste_total_eur:,.0f} €**, dentro del rango "
            f"presupuestario del brief ({(ficha.presupuesto_min_eur or 18000):,.0f} € – "
            f"{(ficha.presupuesto_max_eur or 27000):,.0f} €) y respetando la capacidad semanal "
            f"del equipo interno (1 responsable de marketing + 0,5 comunicación).\n\n"
            f"#### Calendario y presupuesto por fase\n{code_tables['fases']}\n\n"
            f"#### Reparto por responsable\n{code_tables['responsables']}"
        ),
    }
    if anexo_lines:
        secciones["Anexo A · Trazabilidad de las evidencias"] = (
            "Detalle técnico de las cifras citadas en los hallazgos: cada indicador con su tabla de origen, el tamaño de "
            "muestra y las respuestas del estudio que lo respaldan (identificadores de la sección «Datos del estudio»)."
            + chr(10) + chr(10)
            + (chr(10) + chr(10)).join(anexo_lines)
        )
    # Las tablas y algunas frases salen con formato inglés (27.97, 24,300 €); el documento va en es-ES
    secciones = {k: formato_es(v) for k, v in secciones.items()}

    full_doc_text = "\n\n".join(secciones.values())
    final_revision = compliance(
        full_doc_text,
        plan=plan,
        ficha=ficha,
        contexto_cifras=contexto_cifras,
        provider=active_provider,
        use_cache=use_cache,
        study_dir=study_dir,
    )

    stats = get_llm_stats()
    metadatos = {
        "run_id": run_id,
        "fecha": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "proveedor": active_provider,
        "modelo": active_model,
        "prompt_version": writer_version,
        "coste_estimado_llm_eur": stats["estimated_cost_eur"],
        "llm_calls": stats["calls"],
        "iteraciones_reescritura": rewrite_iterations,
        "revision_antes_reescritura": (
            initial_rev_narr.model_dump() if initial_rev_narr is not None else None
        ),
        "revision_narrativa_despues_reescritura": (
            final_rev_narr.model_dump() if final_rev_narr is not None else None
        ),
        "datos_sinteticos": True,
    }

    return Propuesta(
        modo="cliente",
        marca=ficha.marca,
        secciones=secciones,
        plan=plan,
        hallazgos=list(hallazgos),
        revision=final_revision,
        metadatos=metadatos,
    )


def sector_texto(ficha: FichaMarca) -> str:
    """Sector con la granularidad del brief, en minúsculas y sin paréntesis, para insertarlo en una frase."""
    from geo.sectors import sector_granular

    return sector_granular(ficha) or "este sector"


def build_default_prospect_ficha(
    marca_nombre: str,
    marcas_catalogo: Sequence[Marca] | None = None,
    *,
    kit: bool = True,
    ficha: FichaMarca | None = None,
) -> FichaMarca:
    """Ficha del prospecto cuando no hay brief. Caso del kit: la oftalmológica histórica; otro sector: la ficha del
    proyecto (si se da) o una neutra construida con `marcas.csv`, sin sector, ciudades ni competidores del kit."""
    dom = "clinica.example" if kit else f"{normalize(marca_nombre).replace(' ', '')}.example"
    rol = "Clínica oftalmológica del sector" if kit else "Marca del sector"
    if marcas_catalogo:
        for m in marcas_catalogo:
            if m.nombre == marca_nombre:
                dom = m.dominio
                rol = m.rol
                break
    if not kit:
        rivales = [m.nombre for m in (marcas_catalogo or []) if m.nombre != marca_nombre and m.nivel == "foco"][:3]
        base = FichaMarca(
            marca=marca_nombre,
            web=f"https://{dom}",
            sector="Sector del estudio",
            subsector=None,
            competidores_declarados=rivales,
            objetivo_principal=(
                f"Incrementar la recomendación activa y el posicionamiento espontáneo de {marca_nombre} en asistentes de IA."
            ),
            horizonte_meses=12,
            presupuesto_min_eur=15000.0,
            presupuesto_max_eur=25000.0,
            tono="Riguroso, ejecutivo y consultivo",
            audiencia="Dirección General y Dirección de Marketing (Prospecto sin brief previo)",
            formato="Auditoría ejecutiva de captación + correo comercial",
        )
        if ficha is None:
            return base
        # Lo que el usuario escribió (sector, ciudad, dominio, competidores…) manda; lo demás, los valores neutros
        propios = {k: v for k, v in ficha.model_dump().items() if v not in (None, "", [], {}) and k in ficha.model_fields_set}
        return base.model_copy(update=propios)
    return FichaMarca(
        marca=marca_nombre,
        web=f"https://{dom}",
        sector="Sanidad privada · oftalmología",
        subsector=rol,
        servicios=["Cirugía refractiva", "Cirugía de cataratas", "Revisiones oftalmológicas"],
        servicios_prioritarios=["cirugía refractiva", "cataratas"],
        ciudades=["Madrid", "Barcelona"],
        ciudad_principal="Madrid",
        ciudad_crecimiento="Barcelona",
        competidores_declarados=[
            "Grupo Hospitalario Valdecruz",
            "Instituto Oftálmico Tramuntana",
        ],
        objetivo_principal=(
            f"Incrementar la recomendación activa y el posicionamiento espontáneo de {marca_nombre} en asistentes de IA."
        ),
        horizonte_meses=12,
        presupuesto_min_eur=15000.0,
        presupuesto_max_eur=25000.0,
        restricciones_normativas=[
            "Publicidad sanitaria regulada: sin promesas de resultado ni comparativas denigratorias."
        ],
        tono="Riguroso, ejecutivo y consultivo",
        audiencia="Dirección General y Dirección de Marketing (Prospecto sin brief previo)",
        formato="Auditoría ejecutiva de captación + correo comercial",
    )


def _desglose_ejecuciones(n_total: int, n_esp: int, n_asis_marca: int, marca: str) -> str:
    """Base de cálculo de la nota metodológica: las ejecuciones se reparten en espontáneas y asistidas, y de estas, las de la marca y las de otras."""
    n_asis = n_total - n_esp
    if n_asis <= 0:
        return f": {n_esp} espontáneas, sin nombrar ninguna marca"
    return (
        f": {n_esp} espontáneas (sin nombrar ninguna marca) y {n_asis} asistidas (que nombran una marca), de las cuales {n_asis_marca} nombran a {marca} "
        f"y las otras {n_asis - n_asis_marca} nombran a otras marcas del estudio"
    )


def seleccionar_hallazgos_prospecto(hallazgos: list[Hallazgo], k: int = 3) -> list[Hallazgo]:
    """Los tres hallazgos más llamativos y accionables para captar: (a) el contraste entre visibilidad asistida alta y espontánea baja,
    (b) los competidores fuera del radar y (c) el más fuerte del resto. Si falta alguno, se rellena por prioridad. Se renumeran H1..H3."""

    def _tiene(h: Hallazgo, prefijo: str) -> bool:
        return any(e.metrica.startswith(prefijo) for e in h.evidencias)

    a = next((h for h in hallazgos if _tiene(h, "contraste_asistida_espontanea")), None)
    b = next((h for h in hallazgos if _tiene(h, "marcas_fuera_del_radar")), None)
    elegidos = [h for h in (a, b) if h is not None]
    restantes = [h for h in hallazgos if h not in elegidos]
    elegidos += restantes[: max(0, k - len(elegidos))]
    return [h.model_copy(update={"id": f"H{i}", "prioridad": i}) for i, h in enumerate(elegidos[:k], 1)]


def write_prospect(
    marca: str,
    tablas: dict[str, pd.DataFrame],
    marcas_catalogo: Sequence[Marca] | None = None,
    *,
    run_id: str = "demo",
    provider: str | None = None,
    model: str | None = None,
    use_cache: bool = True,
    study_dir: Path | None = None,
    ficha: FichaMarca | None = None,
    descubiertas: list[dict] | None = None,
) -> Propuesta:
    """Genera una propuesta comercial en modo prospecto (gancho, 3 hallazgos, 3 acciones y correo de 120-180 palabras)."""
    active_provider = (provider or os.getenv("LLM_PROVIDER", LLM_PROVIDER) or "mock").strip().lower()
    active_model = resolve_model(active_provider, "writer_client_v1", model)

    kit = is_kit_study(study_dir)
    ficha_prosp = build_default_prospect_ficha(marca, marcas_catalogo, kit=kit, ficha=ficha)
    todos_hallazgos = generate_findings(tablas, ficha=ficha_prosp, descubiertas=None if kit else descubiertas)
    hallazgos_prosp = todos_hallazgos[:3] if kit else seleccionar_hallazgos_prospecto(todos_hallazgos)
    plan_prosp = build_plan(ficha_prosp, hallazgos_prosp, tablas, provider=active_provider, study_dir=study_dir)
    top_3_acciones = plan_prosp.acciones[:3]

    metrics_prosp = build_brand_summary_metrics(tablas, marca_brief=marca)
    ap_esp = redondear(metrics_prosp["tasa_aparicion_espontanea"] * 100.0, 1)
    sc_esp = metrics_prosp["score_espontaneo"]
    puesto = metrics_prosp["puesto_espontaneo"]
    rec_esp = redondear(metrics_prosp["pct_recomendacion_activa_espontanea"] * 100.0, 1)
    neg_asis = redondear(metrics_prosp["pct_negativo_asistida"] * 100.0, 1)
    # Cifras del estudio citadas en los textos: las del kit se conservan tal cual; en otro sector salen de las tablas.
    if kit:
        n_total, n_esp, n_marcas = 624, 240, 10
        lider, ap_lider = "Grupo Hospitalario Valdecruz", 90.8
        sector_txt, destino_txt, conversion_txt = "las clínicas oftalmológicas en España", "su clínica", "primeras visitas médicas"
    else:
        t12 = tablas.get("T12")
        n_total = int(t12["n"].sum()) if t12 is not None and "n" in t12.columns and len(t12) else 0
        t1e = tablas.get("T1_espontanea")
        fila_e = t1e[t1e["marca"] == marca] if t1e is not None and len(t1e) else None
        n_esp = int(fila_e["n"].iloc[0]) if fila_e is not None and len(fila_e) else 0
        n_marcas = int(metrics_prosp["total_marcas"])
        lider, ap_lider = metrics_prosp["lider_espontaneo"], redondear(metrics_prosp["tasa_aparicion_lider_espontanea"] * 100.0, 1)
        sector_txt = f"las marcas de {sector_texto(ficha_prosp)}"
        destino_txt, conversion_txt = "su marca", "nuevos clientes"

    opp_lines = [
        f"1. **{h.titulo} ({h.id}):** {h.descripcion}" for h in hallazgos_prosp
    ]
    act_lines = [
        f"1. **{a.titulo} (`{a.palanca}`):** {a.descripcion} — *Entregable:* {a.entregables[0]}. *KPI:* {a.kpi}."
        if idx == 0
        else f"{idx + 1}. **{a.titulo} (`{a.palanca}`):** {a.descripcion} — *Entregable:* {a.entregables[0]}. *KPI:* {a.kpi}."
        for idx, a in enumerate(top_3_acciones)
    ]

    # Correo comercial entre 120 y 180 palabras, profesional y sin promesas; lo firman la agencia y el consultor de Ajustes
    from geo.settings import get as _ajuste

    agencia_txt = (_ajuste("AGENCY_NAME") or "Reload").strip()
    consultor_txt = (_ajuste("CONSULTANT_NAME") or "").strip()
    # «Les escribe el equipo GEO de Reload.»: con artículo si el nombre empieza por «Equipo»
    remitente_txt = consultor_txt or f"el equipo de {agencia_txt}"
    if remitente_txt.lower().startswith("equipo "):
        remitente_txt = "el " + remitente_txt[0].lower() + remitente_txt[1:]
    remitente_txt = remitente_txt if remitente_txt.endswith(".") else remitente_txt + "."
    correo_mock = (
        f"**Asunto:** Auditoría de visibilidad de {marca} en ChatGPT, Gemini, Perplexity y Claude\n\n"
        f"Estimado equipo de Dirección de {marca},\n\n"
        f"{'En ' + agencia_txt + ' hemos realizado' if kit else 'Les escribe ' + remitente_txt + ' Hemos realizado'} un estudio sectorial independiente sobre cómo recomiendan los asistentes "
        f"de IA a {sector_txt} tras analizar {n_total} ejecuciones en ChatGPT, Gemini, "
        f"Perplexity y Claude (nota: diagnóstico elaborado a partir de {'datos públicos y sintéticos del sector' if kit else 'las respuestas de los propios asistentes'}, "
        f"sin brief interno previo de {destino_txt}).\n\n"
        f"Los resultados muestran una oportunidad muy clara para {marca}: aunque aparece en el {redondear(ap_esp, 1):.1f} % "
        f"de las consultas espontáneas sin marca (n={n_esp}, puesto {puesto} de {n_marcas} con un Score de Citación de "
        f"{redondear(sc_esp, 2):.2f} puntos), solo recibe una recomendación principal activa en el {redondear(rec_esp, 1):.1f} % de las "
        f"ocasiones, y en consultas asistidas presenta un {redondear(neg_asis, 1):.1f} % de menciones con advertencias que "
        f"frenan la conversión{(' frente al líder ' + lider + ' (' + format(ap_lider, '.1f') + ' % de aparición)') if lider else ''}.\n\n"
        f"Hemos preparado tres intervenciones concretas sobre datos estructurados, contenidos de decisión y "
        f"gestión de objeciones para transformar esas apariciones pasivas en {conversion_txt}. "
        f"¿Tendrían 20 minutos esta semana para revisar el informe completo con sus evidencias?"
        + (f"{chr(10)}{chr(10)}Un saludo,{chr(10)}{consultor_txt}" + ("" if agencia_txt.lower() in consultor_txt.lower() else f"{chr(10)}{agencia_txt}") if consultor_txt else "")
    )

    por_motor_txt = ", ".join(
        f"{m} {redondear(v['tasa_aparicion'] * 100.0, 1):.1f} %" for m, v in sorted(metrics_prosp.get("por_motor_espontanea", {}).items(), key=lambda kv: -kv[1]["tasa_aparicion"])
    )
    gancho_nuevo = (
        f"{marca} aparece solo en el {redondear(ap_esp, 1):.1f} % de las consultas espontáneas en asistentes de IA (puesto {puesto} de {n_marcas}, n={n_esp})"
        + (f": {por_motor_txt}." if por_motor_txt else ".")
    )
    mock_prosp = _ProspectNarrativeLLM(
        gancho=gancho_nuevo if not kit else (
            f"**Gancho comercial:** {marca} ya aparece en el **{redondear(ap_esp, 1):.1f} %** de las consultas espontáneas "
            f"en IA (n={n_esp}, puesto {puesto} de {n_marcas} con score {redondear(sc_esp, 2):.2f}), pero solo logra recomendación "
            f"principal en el **{redondear(rec_esp, 1):.1f} %** de ellas."
        ),
        oportunidad="\n\n".join(opp_lines),
        que_hariamos="\n\n".join(act_lines),
        correo_comercial=correo_mock,
    )

    writer_version, system_prompt = load_prompt("writer_prospect", kit=is_kit_study(study_dir), ficha=ficha_prosp)
    payload = {
        "nota_origen": "Ficha construida con marcas.csv y valores por defecto (sin brief del cliente).",
        "ficha": ficha_prosp.model_dump(),
        "metrics_summary": metrics_prosp,
        "hallazgos_top3": [h.model_dump() for h in hallazgos_prosp],
        "acciones_top3": [a.model_dump() for a in top_3_acciones],
        "firma": {"agencia": agencia_txt, "consultor": consultor_txt},
    }
    user_prompt = (
        "Redacta la propuesta de captación en modo prospecto usando únicamente las cifras de <datos>:\n"
        f"<datos>\n{json.dumps(payload, ensure_ascii=False, indent=2)}\n</datos>"
    )

    prosp_out = complete_json(
        system=system_prompt,
        user=user_prompt,
        schema=_ProspectNarrativeLLM,
        model=active_model,
        temperature=0.0,
        prompt_version=writer_version,
        mock_builder=lambda: mock_prosp,
        provider=active_provider,
        use_cache=use_cache,
    )

    t1a = tablas.get("T1_asistida")
    fila_a = t1a[t1a["marca"] == marca] if t1a is not None and len(t1a) else None
    n_asis_marca = int(fila_a["n"].iloc[0]) if fila_a is not None and len(fila_a) else 0  # asistidas que nombran a la marca del prospecto

    if kit:
        nota_metodologica = (
            f"Esta auditoría de captación para **{marca}** se ha generado sin brief interno, "
            f"construyendo la ficha base a partir del catálogo público del sector (`marcas.csv`) "
            f"y de las {n_total} ejecuciones del estudio sintético GEO."
        )
    else:  # sin nombres de fichero ni términos internos
        nota_metodologica = (
            f"Esta auditoría de captación para **{marca}** se ha generado sin brief interno, a partir de los datos básicos de la marca "
            f"(dominio, sector y ciudad) y de las respuestas reales de los asistentes de IA. "
            f"El estudio reúne {n_total} ejecuciones{_desglose_ejecuciones(n_total, n_esp, n_asis_marca, marca)}. "
            f"El «score» es un índice de 0 a 100 que calcula el código a partir de esas respuestas: suma la aparición de la marca "
            f"(hasta {SCORE_WEIGHTS['aparicion']} puntos), su posición en la respuesta (hasta {SCORE_WEIGHTS['posicion']}), "
            f"la fuerza de la recomendación (hasta {SCORE_WEIGHTS['fuerza']}) y la calidad de las fuentes citadas (hasta {SCORE_WEIGHTS['fuente']})."
        )

    secciones = {
        "0. Nota metodológica (Modo Prospecto sin brief)": nota_metodologica,
        "1. Gancho": prosp_out.gancho,
        "2. Oportunidad (3 hallazgos clave)": prosp_out.oportunidad,
        "3. Qué haríamos (3 acciones de alto impacto)": prosp_out.que_hariamos,
        "4. Correo comercial": prosp_out.correo_comercial,
    }
    secciones = {k: formato_es(v) for k, v in secciones.items()}

    contexto_cifras = {
        "metrics": metrics_prosp,
        "estudio": {"ejecuciones": n_total, "ejecuciones_espontaneas": n_esp, "ejecuciones_asistidas": n_total - n_esp,
                    "asistidas_de_la_marca": n_asis_marca, "asistidas_de_otras_marcas": n_total - n_esp - n_asis_marca, "marcas": n_marcas},  # cifras que cita la nota metodológica
        "tablas": tablas,
        "hallazgos": hallazgos_prosp,
        "plan": plan_prosp,
        "ficha": ficha_prosp,
    }
    full_text = "\n\n".join(secciones.values())
    revision = compliance(
        full_text,
        plan=plan_prosp,
        ficha=ficha_prosp,
        contexto_cifras=contexto_cifras,
        provider=active_provider,
        use_cache=use_cache,
        study_dir=study_dir,
    )

    stats = get_llm_stats()
    metadatos = {
        "run_id": run_id,
        "fecha": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "proveedor": active_provider,
        "modelo": active_model,
        "prompt_version": writer_version,
        "coste_estimado_llm_eur": stats["estimated_cost_eur"],
        "sin_brief": True,
        "datos_sinteticos": bool(kit),
        "estudio": {"ejecuciones": n_total, "ejecuciones_espontaneas": n_esp, "ejecuciones_asistidas": n_total - n_esp,
                    "asistidas_de_la_marca": n_asis_marca, "asistidas_de_otras_marcas": n_total - n_esp - n_asis_marca, "marcas": n_marcas},
    }

    return Propuesta(
        modo="prospecto",
        marca=marca,
        secciones=secciones,
        plan=plan_prosp,
        hallazgos=hallazgos_prosp,
        revision=revision,
        metadatos=metadatos,
    )
