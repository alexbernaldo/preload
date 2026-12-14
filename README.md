# Preload · GEO Copilot

### De la presencia en asistentes de IA a una propuesta estratégica y comercial auditable, en una tarde.

**Python 3.11+ · FastAPI · React 18 · TypeScript · Tailwind · Pydantic · OpenRouter · ChatGPT · Gemini · Perplexity · Claude**

---

Preload es una estación de trabajo local para consultores de **GEO (Generative Engine Optimization)**. Convierte el briefing de una marca —o una marca en frío sin brief— y la respuesta real de los principales motores conversacionales (**ChatGPT, Gemini, Perplexity y Claude**) en un diagnóstico cuantitativo trazable, hallazgos priorizados con evidencia textual, un plan estratégico a 12 meses presupuestado y una propuesta ejecutiva lista para entregar en `.docx` o `.md`.

**La regla de oro del producto:** las cifras las calcula siempre el código; la IA solo interpreta y redacta. Cada porcentaje, puntuación y presupuesto en la propuesta final está respaldado por las tablas del estudio y verificado antes de exportar.

---

## Contenido

- [Por qué destaca](#por-qué-destaca)
- [Qué hace de principio a fin](#qué-hace-de-principio-a-fin)
- [Flujos de trabajo](#flujos-de-trabajo)
- [Arquitectura y rigor técnico](#arquitectura-y-rigor-técnico)
- [Instalación y puesta en marcha](#instalación-y-puesta-en-marcha)
- [Configuración y control de gasto](#configuración-y-control-de-gasto)
- [Modo presentación y modo compartido](#modo-presentación-y-modo-compartido)
- [Verificación y tests](#verificación-y-tests)
- [Estructura del repositorio](#estructura-del-repositorio)
- [Documentación adicional](#documentación-adicional)

---

## Por qué destaca

- **Cero alucinaciones numéricas.** Ningún modelo calcula métricas ni presupuestos. El motor determinista (`geo/metrics.py`) genera las tablas `T1`–`T12` y el Agente Revisor (`geo/reviewer.py`) audita cada cifra y cada entidad del documento final frente a los datos reales del estudio antes de aprobar la exportación.
- **Espontánea y asistida, siempre separadas.** El diagnóstico distingue en todo momento lo que ocurre cuando el usuario pregunta sin nombrar la marca (visibilidad orgánica real) de lo que ocurre cuando pregunta directamente por ella o la compara con competidores.
- **Modo Cliente y Modo Prospecto.** Trabaja tanto con el brief completo de un cliente (`.docx` o `.md`) como con una marca en frío (solo nombre, dominio, sector y ciudad) para generar un dossier de captación y un correo comercial listo para enviar.
- **Estudio en vivo o importación CSV.** Consulta directamente a ChatGPT, Gemini, Perplexity y Claude mediante OpenRouter —con búsqueda web configurable por motor— o carga estudios externos en formato CSV con validación automática de esquema.
- **Descubrimiento de competidores ocultos.** Detecta automáticamente las marcas que los asistentes recomiendan en sus respuestas aunque no figuren en el brief, y permite incorporarlas al estudio y recalcular todo el diagnóstico en un clic.
- **4 puntos de control humanos.** El consultor no recibe una caja negra: valida la ficha del cliente, el contraste competitivo, los hallazgos clave y el plan de acción antes de cerrar la propuesta.
- **Control de gasto antes de ejecutar.** Ninguna llamada con coste se lanza sin estimación previa y confirmación. Incluye topes duros por proyecto (`MAX_BUDGET_EUR`) y límite máximo de llamadas (`MAX_LLM_CALLS`).
- **Listo para enseñar y compartir.** Incluye un modo presentación para grabar o proyectar sin exponer claves ni trazas internas, y un modo compartido (`HOSTED=1`) para abrir acceso temporal a un invitado con código y presupuesto acotado.

---

## Qué hace de principio a fin

| Capacidad | Qué ofrece al consultor |
|---|---|
| **Asistente de proyecto** | Crea proyectos en modo **Cliente** o **Prospecto**, extrae automáticamente la `FichaMarca` del brief y detecta datos faltantes antes de empezar. |
| **Estudio en vivo (OpenRouter)** | Propone competidores y banco de preguntas del sector, estima el coste exacto y ejecuta consultas multi-motor (Rápido, Estándar o Completo) con búsqueda web configurable por motor y reanudación ante cortes. |
| **Carga de estudios CSV** | Ingesta y validación estricta de los 5 archivos canónicos (`ejecuciones.csv`, `marcas.csv`, `banco_prompts.csv`, `motores.csv`, `metricas_agregadas.csv`). |
| **Diagnóstico (`T1`–`T12`)** | Score de Citación (`0–100`), tasa de aparición, posición media, sentimiento, fuerza de recomendación, desglose por motor, ciudad, etapa del embudo y perfil de fuentes citadas. |
| **Motor de hallazgos (`H1`–`H7`)** | Reglas deterministas `R1`–`R10` que priorizan brechas geográficas, debilidades por motor, fortalezas reputacionales y omisiones competitivas con enlace directo a cada `EJ-xxxx`. |
| **Plan estratégico a 12 meses** | Plan en 4 fases (`Fases 0–3`) con matriz esfuerzo/impacto, cronograma semanal, validación de dependencias sin ciclos y ajuste automático al presupuesto y horas semanales del equipo cliente. |
| **Simulador What-If** | Simulación interactiva del Score de Citación espontáneo por ciudad, motor, fuerza media y porcentaje de fuentes de calidad, con traslado directo de objetivos al plan. |
| **Propuesta y exportación** | Redacción estructurada con tablas inyectadas por código, sello de verificación del revisor, trazabilidad de origen por sección y descarga en `.docx` y `.md`. |

---

## Flujos de trabajo

### 1. Modo Cliente (brief + estudio en vivo o CSV)
1. Pulsa **Nuevo proyecto** y selecciona **Cliente (tengo su brief)**.
2. Sube el briefing en `.docx` o `.md` (o pega el texto). El sistema extrae restricciones de presupuesto, ciudades, competidores declarados y campos ausentes.
3. Elige entre **Generar estudio en vivo con IA** (proponiendo marcas y banco de preguntas) o **Subir datos del estudio (CSV)**.
4. Lanza el análisis y revisa los **4 puntos de control**:
   - **Punto 0:** Ficha técnica del cliente y restricciones presupuestarias.
   - **Punto 1:** Contraste de competidores declarados frente al líder real y competidores omitidos.
   - **Punto 2:** Hallazgos priorizados con acceso a evidencias textuales exactas.
   - **Punto 3:** Plan estratégico a 12 meses, matriz esfuerzo/impacto, cronograma y propuesta exportable en `.docx` y `.md`.

### 2. Modo Prospecto (marca en frío, sin brief)
1. Selecciona **Prospecto** e indica únicamente marca, dominio, sector y ciudad.
2. Preload propone competidores y preguntas del sector, ejecuta el estudio en los cuatro asistentes y calcula el diagnóstico.
3. Redacta automáticamente una propuesta de captación con gancho inicial, 3 hallazgos principales, 3 acciones recomendadas, nota metodológica generada por código y correo comercial listo para enviar.

---

## Arquitectura y rigor técnico

Preload separa de forma estricta la interfaz reactiva, la API con streaming de progreso en tiempo real y el motor analítico determinista:

```
┌───────────────────────────────── NAVEGADOR ─────────────────────────────────┐
│  React 18 + TypeScript (Vite + Tailwind + Geist Font)                       │
│  React Router · TanStack Query · Cliente OpenAPI tipado (openapi-fetch)     │
│  EventSource (SSE) para progreso en tiempo real + respaldo por sondeo       │
└───────────────────────────────┬───────────────────────────────▲─────────────┘
                                │ HTTP JSON /api/*              │ SSE /api/projects/{id}/events
┌───────────────────────────────▼───────────────────────────────┴─────────────┐
│  FastAPI (backend/)                                                         │
│  Routers: acceso · projects · inputs · study · run · checkpoints ·          │
│           results · exports · settings · estimates · traces                 │
│  Servicios: ProjectStore · JobRunner · EventBus · compartido (HOSTED)       │
└───────────────────────────────┬─────────────────────────────────────────────┘
                                │ Llamadas Python nativas
┌───────────────────────────────▼─────────────────────────────────────────────┐
│  geo/ (Motor analítico y de consultoría)                                    │
│  loader · detection · judge · metrics · findings · market ·                 │
│  strategy · budget · reviewer · writer · export · simulate · llm ·          │
│  sector_profiles/ (general, salud, referencia_kit) · study/ (en vivo)       │
└───────────────────────────────┬─────────────────────────────────────────────┘
                                │ Persistencia en disco
        data/projects/<id>/  ·  data/cache/  ·  .env
```

### Garantías verificadas sobre el caso de referencia
- **Detección de menciones (`geo/detection.py`):** **133 / 133 (`100,0 %`)** de exactitud en aparición, posición y peso posicional frente a `muestra_evaluada.csv`.
- **Juez híbrido (`geo/judge_rules.py` + `geo/judge.py`):** **100,0 %** ($\kappa = 1{,}000$) en `tipo_mencion`, `fuerza` y `sentimiento`; **78,2 %** global ($\kappa = 0{,}715$) en `tipo_fuente`.
- **Verificador del Revisor (`geo/reviewer.py`):** **578 / 578 cifras trazables (`100 %`)**, bloqueo de entidades no catalogadas y **0 incidencias** de cumplimiento normativo.
- **Defensa contra inyecciones indirectas:** toda respuesta externa de motores o fuentes se encapsula entre etiquetas `<datos>…</datos>` y nunca se interpreta como instrucción.

### Stack tecnológico

| Capa | Tecnología |
|---|---|
| **Frontend** | React 18, TypeScript, Vite, Tailwind, TanStack Query, ECharts, openapi-fetch |
| **Backend** | Python 3.11+, FastAPI, Uvicorn, Pydantic v2, SSE (`EventBus`) |
| **Motor analítico** | pandas, numpy, pyarrow (Parquet), python-docx, scikit-learn |
| **IA y búsqueda** | OpenRouter (ChatGPT, Gemini, Claude, Perplexity) con búsqueda web configurable y caché SHA-256 |
| **Calidad y tests** | pytest, Vitest, Testing Library, Playwright, oxlint, ruff |

---

## Instalación y puesta en marcha

### Requisitos previos
- **Python 3.11+** (probado en 3.11 y 3.13)
- **Node.js 18+** y `npm`

### Instalación en un paso
```bash
make install
```
Crea el entorno virtual `.venv`, instala las dependencias de Python y ejecuta `npm ci` en `frontend/`.

### Modos de ejecución

```bash
# Modo aplicación (producción local: un único proceso y puerto, abre el navegador)
make app

# Modo desarrollo (backend FastAPI con recarga + Vite HMR)
make dev
```

En modo desarrollo, la documentación interactiva de la API está disponible en `/api/docs`.

---

## Configuración y control de gasto

Desde la sección **Ajustes** de la barra lateral puedes configurar la operación sin tocar archivos manualmente:

1. **Clave de OpenRouter (opcional):** introduce tu API key `sk-or-v1-...` y pulsa **Probar conexión** para verificar latencia, gasto acumulado y saldo.
   - *Sin clave:* la aplicación funciona íntegramente con datos CSV locales o el estudio de referencia (`0,00 €` de coste).
   - *Con clave:* habilita estudios en vivo con motores reales y redacción adaptativa.
2. **Modelos y búsqueda por rol:** asigna modelos para juez/extracción, redacción estratégica, propuesta de marcas/banco y cada motor del estudio en vivo, junto con su estrategia de búsqueda web.
3. **Topes presupuestarios:** límite por defecto de `5,00 €` por proyecto (`MAX_BUDGET_EUR`), máximo de `1.500` llamadas y concurrencia configurable (`8`).
   - Estudio en vivo **Rápido** (1 repetición): ~`0,15 €`
   - Estudio en vivo **Estándar** (2 repeticiones): ~`0,50 €`
   - Estudio en vivo **Completo** (3 repeticiones): ~`1,20 €`

---

## Modo presentación y modo compartido

- **Modo presentación (Ajustes):** oculta la clave de API, su máscara, la ruta de datos en disco y la pestaña «Calidad y trazas». Pensado para grabar demos o proyectar ante clientes.
- **Modo compartido (`HOSTED=1`):** permite enseñar la aplicación a un invitado desde tu equipo mediante un túnel gratuito de Cloudflare:
  - Código de acceso almacenado únicamente como hash PBKDF2 en `.env`.
  - Sesión con caducidad y bloqueo automático tras intentos fallidos.
  - Ajustes y proyectos de ejemplo en solo lectura, con proyectos propios por sesión.
  - Clave opcional del invitado solo en memoria y tope de gasto compartido (`SHARED_BUDGET_EUR`).
  - Arranque y parada con `scripts\compartir.ps1` y `scripts\parar_compartir.ps1` (guía completa en [`docs/compartir.md`](docs/compartir.md)).

---

## Verificación y tests

```bash
# Suite completa: backend (pytest) + frontend (typecheck + vitest)
make test

# Solo backend
.venv/bin/pytest -q

# Solo frontend
cd frontend && npm run typecheck && npm test

# End-to-End con Playwright
make e2e
```

Los tests nunca realizan llamadas reales a la red (utilizan `scripts/fake_openrouter.py` y `monkeypatch`).

---

## Estructura del repositorio

```
preload/
├── geo/                 # Motor analítico: detección, juez, métricas, hallazgos, estrategia, revisor y redactor
│   ├── engines/         # Conectores OpenRouter y motores individuales
│   ├── prompts/         # Prompts versionados (_v1, _v2) con encapsulación <datos>
│   ├── sector_profiles/ # Perfiles sectoriales (general, salud, referencia_kit)
│   └── study/           # Generación de marcas, banco de preguntas y runner en vivo
├── backend/             # API FastAPI, routers REST, EventBus (SSE) y middleware HOSTED
├── frontend/            # SPA React 18 + TypeScript + Vite + Tailwind + ECharts
├── contracts/           # Contrato OpenAPI (openapi.yaml) y eventos SSE (events.md)
├── scripts/             # Arranque (geo_copilot.py), fake_openrouter.py, compartir.ps1, utilidades
├── tests/               # Tests unitarios, API, referencia y verificación documental
├── e2e/                 # Suites Playwright
└── docs/                # Guías de modo compartido y demo
```

---

## Documentación adicional

- [`ARQUITECTURA.md`](ARQUITECTURA.md) — Diseño detallado de capas, decisiones técnicas, trazabilidad numérica y validación del juez.
- [`PRODUCT.md`](PRODUCT.md) — Definición de producto, tono, usuarios y principios de diseño.
- [`RESUMEN_IMPLEMENTACION.md`](RESUMEN_IMPLEMENTACION.md) — Desglose completo de fases (`F0`–`F16`) y cifras verificadas.
- [`docs/compartir.md`](docs/compartir.md) — Guía paso a paso para compartir la aplicación con invitados vía Cloudflare.
- [`CHANGELOG.md`](CHANGELOG.md) — Historial de cambios de la versión MVP.
