# Demo en vídeo · guion y preparación

Demo **real** de Preload con un sector distinto al del kit (la academia de idiomas de los tests), con OpenRouter de pago y los
cuatro asistentes reales. Duración objetivo: **3–4 minutos**.

> Estado: preparación hecha con el servidor falso y datos simulados (Fases 1–5). Las llamadas reales empiezan en la Fase 6,
> con tu confirmación antes de cada paso. Las cifras de coste de este documento son **estimaciones**; el coste real lo informa
> OpenRouter en cada respuesta y la aplicación lo suma en el panel de progreso.

## 1. Antes de grabar (lista de comprobación)

1. **`.env`** con `LLM_PROVIDER=openrouter`, `OPENROUTER_API_KEY` y los modelos de la sección 2. Nunca se muestra en pantalla.
2. **Ajustes → Modo presentación: activado.** Oculta la clave (también su máscara), la ruta de la carpeta de datos (lleva el
   nombre de usuario de Windows) y la pantalla «Calidad y trazas». Se activa y desactiva al instante.
3. **Validar los modelos:** en Ajustes, «Probar conexión». Si algún id ya no existe, la pantalla lo avisa y el lanzamiento se
   bloquea; si no se pudo consultar el catálogo, avisa de que no se han podido validar.
4. **Ensayar una vez y grabar desde caché.** Cada respuesta pagada (motores, juez, ficha, estrategia, redacción, revisión,
   propuesta de marcas y banco) queda en `cache/`. Al repetir el proyecto con el **mismo brief, mismas marcas y banco, mismo
   tamaño y mismos modelos**, la grabación no gasta llamadas y termina en segundos. Un proyecto nuevo reutiliza la caché (es
   global); lo que la invalida: cambiar un modelo, un prompt, el número de repetición o el texto de una respuesta.
5. **Proyecto nuevo, no el del ensayo,** para que el vídeo empiece desde cero (los proyectos antiguos conservan trazas viejas).
6. **Red:** en redes con inspección TLS (esta máquina) la app usa el almacén de certificados de Windows (`truststore`, ya
   incluido en `requirements.txt`). Si `Probar conexión` da error de certificado, es lo primero que hay que mirar.
7. Cerrar la consola y las pestañas con datos personales. Resolución 1440×900 o similar (es la usada en las capturas).

## 2. Modelos recomendados por rol

Catálogo público de OpenRouter (`GET /models`, sin clave ni gasto) consultado el **2026-11-04**; los ids y precios cambian con
frecuencia, así que se valida de nuevo antes de la Fase 6. Precios en USD por millón de tokens y por búsqueda web
(`pricing.web_search` del catálogo). Instantánea completa en `docs/catalogo_modelos_demo.json`.

| Rol (variable) | Modelo | Entrada | Salida | Búsqueda | Por qué |
|---|---|---|---|---|---|
| ChatGPT (`ENGINE_MODEL_CHATGPT`) | `openai/gpt-6.1-terra` | 1,00 | 5,00 | 0,010 | gama media de OpenAI con búsqueda web; representa al asistente sin disparar el coste |
| Gemini (`ENGINE_MODEL_GEMINI`) | `google/gemini-3.8-flash` | 0,83 | 4,12 | 0,014 | Flash actual de Google con búsqueda |
| Claude (`ENGINE_MODEL_CLAUDE`) | `anthropic/claude-haiku-5.5` | 0,10 | 0,50 | 0,010 | Haiku actual: el más barato de los cuatro con búsqueda web |
| Perplexity (`ENGINE_MODEL_PERPLEXITY`) | `perplexity/sonar` | 1,00 | 1,00 | 0,005 | **sonar nativo**: ya integra la búsqueda y las citas |
| Juez, ficha, revisor, fuentes (`LLM_MODEL`) | `anthropic/claude-haiku-5.5` | 0,10 | 0,50 | — | barato y sólido con salida JSON estructurada |
| Propuesta de marcas y banco (`LLM_MODEL_PROPOSER`) | `anthropic/claude-haiku-5.5` | 0,10 | 0,50 | 0,010 | igual que el juez; las marcas se proponen con búsqueda web |
| Estrategia y redacción (`LLM_MODEL_WRITER`) | `anthropic/claude-sonnet-5.5` | 2,00 | 10,00 | — | es lo que lee el cliente: se justifica el modelo mayor |

Alternativas si hay que abaratar: `openai/gpt-6-luna` (0,10 / 0,50) para ChatGPT y `google/gemini-3.5-flash-lite`
(0,30 / 2,50) para Gemini. Los ids que traía la aplicación por defecto (`openai/gpt-4o-mini`, `google/gemini-2.5-flash`,
`anthropic/claude-haiku-4.5`, `anthropic/claude-sonnet-4.5`) **siguen existiendo** en el catálogo, pero son de generaciones
anteriores. Los cuatro asistentes tienen búsqueda web en el catálogo; la aplicación la activa con el plugin web en todos
salvo en Perplexity, que la trae de serie.

En «Datos del estudio», el cajón de ejecución, los tooltips de los gráficos por motor y el anexo de la Propuesta se muestra
siempre **el modelo que respondió de verdad** (por ejemplo «ChatGPT · openai/gpt-6.1-terra»), no el nombre comercial.

## 3. Estimación de coste (con la búsqueda web)

`python scripts/estimar_demo.py` (usa la instantánea de precios; `--online` la refresca). Banco con la forma del kit
(38 instancias P1, 52 en total), cuatro motores, una búsqueda web por consulta de motor:

| Tamaño | Consultas | Motores | Juez | Pasos fijos | Total | Total (0,92 €/$) |
|---|---|---|---|---|---|---|
| Mínimo de la Fase 6 (3 instancias, 1 rep.) | 12 | 0,15 $ | 0,00 $ | 0,18 $ | **0,34 $** | **0,31 €** |
| **Rápido** (P1, 2 rep.) | 304 | 3,89 $ | 0,05 $ | 0,18 $ | **4,13 $** | **3,80 €** |
| **Estándar** (todo, 2 rep.) | 416 | 5,32 $ | 0,07 $ | 0,18 $ | **5,58 $** | **5,13 €** |
| Completo (todo, 3 rep.) | 624 | 7,98 $ | 0,11 $ | 0,18 $ | 8,28 $ | 7,61 € |

Supuestos: 1.800 tokens de entrada y 800 de salida por consulta (200 de entrada en Perplexity); el juez hace como máximo una
llamada por respuesta (850/180 tokens); pasos fijos con un reintento por JSON inválido en marcas, banco y redacción.

**Dos cautelas a comprobar en la Fase 6** con el coste real que devuelve OpenRouter (`usage.cost`):

- La aplicación envía el *plugin web* de OpenRouter. Si lo cobra por resultados (a $4 por 1.000, con 5 resultados ≈ 0,02 $
  por consulta) y no al precio `pricing.web_search` del catálogo, las 228 consultas de motores con plugin del tamaño Rápido
  subirían unos **+2,3 $**.
- Con `MAX_BUDGET_EUR=3` el tamaño Rápido completo **no cabe**: la demo grabada debe ser un tamaño reducido (o subir el tope).
  El estudio mínimo de la Fase 6 (≈ 0,3 €) sí cabe con mucho margen.

## 4. Guion (3–4 minutos)

| Tiempo | Pantalla | Qué se hace | Qué se dice |
|---|---|---|---|
| 0:00 | Proyectos | Mostrar la lista y pulsar «Nuevo análisis». | «Preload mide cuánto recomiendan los asistentes de IA a una marca, y qué hacer para mejorar.» |
| 0:15 | Asistente · pasos 1–2 | Tipo «Cliente», nombre, pegar el brief y «Interpretar texto». | «Partimos del brief del cliente: una academia de idiomas de Valencia. La ficha sale del propio texto.» |
| 0:40 | Asistente · paso 3 | «Generar estudio en vivo con IA»: **Proponer marcas** y **Proponer banco**; elegir **Rápido**. | «Propone marcas y preguntas reales de sus clientes, con búsqueda en la web. Podemos editarlas antes de gastar.» |
| 1:05 | Asistente · paso 4 | Mostrar llamadas y coste previstos, marcar la casilla y **Lanzar análisis**. | «Antes de consumir nada, el coste estimado. Hay que confirmarlo.» |
| 1:20 | Progreso | Abrir el panel «Progreso» (ya cacheado, tarda segundos). | «Consulta a ChatGPT, Gemini, Perplexity y Claude con búsqueda web. Cada cifra la calcula el código, no el modelo.» |
| 1:40 | Competencia · punto de control | Revisar y aprobar. | «Aquí validamos quién es competencia de verdad, también los que el cliente no mencionó.» |
| 1:55 | Diagnóstico | Espontánea frente a asistida; tooltip de «Marca por motor» con el modelo. | «Visibilidad espontánea y asistida, siempre por separado. Cada respuesta indica qué modelo contestó.» |
| 2:25 | Hallazgos y Plan | Un hallazgo con «Ver evidencias»; en Plan, mover un control del simulador. | «Cada hallazgo lleva su evidencia. El plan se recalcula con presupuesto y capacidad del equipo.» |
| 3:00 | Propuesta | Sello del revisor, una sección, anexo de trazabilidad plegado y «Anexo de modelos»; **Descargar .docx**. | «Documento listo para el comité: cifras verificadas, normativa revisada y trazabilidad de los modelos usados.» |
| 3:30 | Cierre | Volver al Resumen. | «Del brief a la propuesta, con cada cifra trazable.» |

Modo de revisión: «Parar en cada punto de control» para enseñar la aprobación humana (con la caché cada pausa dura segundos); si el
tiempo aprieta, «Ejecutar del tirón» y enseñar después las pantallas ya aprobadas.

## 5. Qué no enseñar y qué hacer si algo falla

- **No mostrar** Calidad y trazas (oculta en modo presentación), la consola ni el `.env`.
- **429 o límite de peticiones:** el cliente respeta `Retry-After`; el paso queda en error visible y «Reanudar» no repite lo
  ya pagado.
- **402, sin saldo:** mensaje explícito con el enlace para añadir crédito; reanudar después.
- **Un paso falla:** no se rellena con datos simulados; queda en error y se reintenta. Con un proveedor real nunca aparece
  «generado automáticamente» por un fallo.
- **F5 en cualquier pantalla** funciona (el servidor devuelve la aplicación para las rutas internas).

## 6. Fase 6 · prueba real controlada (hecha el 2026-11-04)

Costes medidos con OpenRouter (USD, con la búsqueda web configurada por motor: `parallel:fast` y Perplexity nativo):

| Concepto | Coste real |
|---|---|
| Consulta a ChatGPT / Gemini (6 resultados) / Claude / Perplexity | 0,004 / 0,009 / 0,002 / 0,0055 $ |
| 12 consultas (3 instancias × 4 motores × 1 repetición) | 0,060 $ |
| Propuesta de marcas con búsqueda externa de 5 resultados | ≈ 0,02 $ (con la búsqueda nativa: 0,059 $) |
| Estrategia y plan (Sonnet 5.5) | 0,079 $ |
| Redacción de la propuesta (7 llamadas) | 0,17 $ |
| Pasos que hay que cerrar antes de grabar | la propuesta de marcas y el banco se cachean por ficha |

Con la búsqueda nativa de Gemini la consulta costó 0,066 $: no es una opción para una demo. Los modelos con razonamiento
gastan parte del tope de salida: por eso `LLM_MAX_TOKENS=10000` y `ENGINE_MAX_TOKENS=3000` (4000 en Gemini).
La app muestra qué búsqueda usó cada asistente (Datos del estudio, cajón de ejecución y Anexo de modelos).

## Opciones futuras: plan gratuito

No se han implementado; se conservan `geo/engines/gemini_engine.py` y todo lo relativo a modelos `:free`. Esto es lo que
conviene tener en cuenta para añadirlas como opción de configuración sin reescribir:

- **Límites de OpenRouter con modelos `:free`:** 20 peticiones por minuto y 50 al día sin créditos (según los datos del
  encargo). Ninguno de los tamaños de la aplicación cabe en 50/día: Rápido ≈ 600 llamadas, Estándar ≈ 850. Un estudio de unas
  12 consultas (p. ej. 2 motores × 6 instancias × 1 repetición) más el juez y los pasos fijos ronda las 36–50.
- **Falta un limitador por minuto** (hoy solo la concurrencia, `LLM_CONCURRENCY`, frena) y **una guarda diaria persistida**
  (`MAX_LLM_CALLS` es por trabajo, no por día). Diferenciar la cuota diaria de la de minuto evitaría reintentos inútiles.
  Ya existe: respeto de `Retry-After`, error visible y reanudación sin repetir lo cacheado.
- **Gemini directo** con su endpoint compatible con OpenAI (`https://generativelanguage.googleapis.com/v1beta/openai`; a
  verificar): `geo/openrouter.py` toma hoy una única URL base y una única clave, así que haría falta resolverlas **por modelo
  o rol** (por ejemplo con un prefijo `gemini/`), añadir `GEMINI_API_KEY` a `geo/settings.py` y `.env.example` y relajar la
  comprobación de clave de `backend/services/runner.py`.
- **Campos no compatibles:** la petición incluye `usage: {include: true}` y `plugins` (búsqueda web de OpenRouter); en otro
  proveedor habría que omitirlos (un 400 es hoy un error no reintentable). La prueba de conexión llama a `/key`, propio de
  OpenRouter. Sin el plugin web los asistentes no devuelven URLs y la tabla de fuentes queda casi vacía.
- **`geo/engines/gemini_engine.py`** (heredado, hoy sin uso en el flujo vivo) ya implementa Gemini con `google_search`
  (*grounding*) y lee `GEMINI_API_KEY` del entorno: es la base natural para tener fuentes reales con Gemini directo.
- **Plugin web con `:free`:** a verificar si OpenRouter lo rechaza o lo cobra aparte sin créditos.
