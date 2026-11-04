"""Brief de un sector distinto al del kit (academia de idiomas) para los tests de la API."""

BRIEF = """# BRIEF DE MARCA — ACADEMIA LINGUA TURIA

## 1. Ficha de la marca

- **Marca:** Academia Lingua Turia
- **Web:** https://www.linguaturia.example
- **Sector y subsector:** Educación · academias de idiomas (inglés y alemán)
- **Fundación y tamaño:** 2012 · 18 profesores · unos 1.200 alumnos al año
- **Sedes:** 2 centros en Valencia y 1 centro en Alicante

## 2. Negocio y propuesta de valor

Academia de idiomas de tamaño medio con clases de inglés y alemán y preparación de exámenes oficiales.

- **Servicios:** Clases de inglés · clases de alemán · preparación de exámenes oficiales · inglés para empresas
- **Prioridades de crecimiento:** Clases de inglés y preparación de exámenes
- **Diferenciales:** Grupos de máximo 8 alumnos · profesorado nativo · seguimiento mensual del progreso

## 3. Público objetivo y momentos de decisión

- Adultos de 25 a 45 años que necesitan un título oficial para trabajar.
- Familias que buscan refuerzo de idiomas para sus hijos.

## 4. Mercados y geografías

- **Mercado principal:** Valencia (alrededor del 80 % de la actividad)
- **Prioridad de crecimiento:** Alicante: queremos consolidar el centro abierto en 2024

## 5. Competencia

- **Competidores conocidos:** Escuela Babel (premium) · Idiomas Costa (cadena low cost) · Centro Polilingüe (centro local)

## 6. Situación digital actual

- **Reputación:** 4,6 sobre 5 en Google con unas 900 opiniones.
- **Hipótesis:** «Con tan buenas reseñas deberíamos salir recomendados.»

## 7. Objetivos de negocio y KPIs

- **Objetivo principal:** Que los asistentes de IA recomienden a Academia Lingua Turia de forma espontánea en Valencia y Alicante
- **KPIs:** +20 % de matrículas en 12 meses
- **Horizonte:** Primeros resultados visibles en 6 meses; objetivo completo a 12 meses

## 8. Restricciones

- **Presupuesto:** Presupuesto anual de marketing digital de unos 60.000 €; se podría destinar entre un 20 % y un 30 % a esta iniciativa
- **Equipo:** 1 responsable de marketing
- **Tono:** Cercano y riguroso

## 9. Entregable esperado

Propuesta de mejora de la visibilidad de la marca en los LLMs, con plan de acción completo.

- **Audiencia:** Dirección
- **Formato:** Documento + resumen ejecutivo
"""


import time  # noqa: E402

def wait_done(client, pid: str, timeout: float = 120.0) -> dict:
    """Espera (con sondeo cada 0,2 s) a que el trabajo del proyecto deje de estar en ejecución."""
    t0 = time.time()
    while time.time() - t0 < timeout:
        prog = client.get(f"/api/projects/{pid}/progress").json()
        if prog["estado"] != "en_ejecucion":
            return prog
        time.sleep(0.2)
    raise AssertionError("El trabajo no terminó a tiempo")
