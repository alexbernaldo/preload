# Changelog

## v1.0-mvp · rama `demo-real`

### Añadido
- **Estudio en vivo con motores reales** (OpenRouter): ChatGPT, Gemini, Claude y Perplexity, con búsqueda web configurable por motor, tope de tokens, respuestas cortadas detectadas y selector de repeticiones.
- **Modo prospecto** (marca sin brief): propuesta de captación con gancho, hallazgos, acciones y correo comercial firmado por «Reload»; nota metodológica generada por código con la definición del score.
- **Descubrimiento de competidores**: marcas recomendadas por los asistentes que el estudio no monitoriza, con alta al estudio y recálculo.
- **Asistente de proyecto** editable (marcas, banco de preguntas, preguntas con ciudad) y archivado de varios proyectos a la vez.
- **Modo presentación** para grabar o proyectar y **vídeo de la demo** (grabación de pantalla real y montaje con subtítulos y zooms).
- **Modo compartido** (`HOSTED=1`): código de acceso con hash, sesión con caducidad, límite de intentos, ajustes y ejemplos en solo lectura, clave propia del invitado en memoria, tope de gasto compartido y scripts `compartir.ps1` / `parar_compartir.ps1` con túnel de Cloudflare (`docs/compartir.md`).
- Comprobación visual con Playwright y cancelación del juez, reanudación de estudios interrumpidos y aviso de modelos sin validar.

### Cambiado
- Redondeo unificado (mitad arriba) y números con espacio no separable ante `%` y `€`.
- Sello del revisor en lenguaje normal: observaciones menores plegadas y bloqueantes siempre visibles.
- Las instituciones públicas se presentan como alternativas que la IA recomienda, no como competidores.
- Documentación actualizada a la aplicación React + FastAPI.

### Corregido
- El botón «Regenerar redacción» de la Propuesta devolvía un error 500 por un argumento no admitido.
- Métricas sin prompts asistidos y revisor sin falsos positivos.
- Respuestas vacías de los motores: no se cachean, se reintentan y cuentan como fallo.
