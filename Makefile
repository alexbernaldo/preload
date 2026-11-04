PY := .venv/bin/python

install:
	python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
	cd frontend && npm ci

# Desarrollo: backend (8000) + Vite (5173) con proxy de /api
dev:
	$(PY) -m uvicorn backend.main:app --reload --port 8000 & cd frontend && npm run dev

build:
	cd frontend && npm run build

# Producción local: un solo proceso y puerto; abre el navegador
app:
	$(PY) scripts/geo_copilot.py

test:
	$(PY) -m pytest -q
	cd frontend && npm run typecheck && npm test

# Con la aplicación en marcha (make app) en BASE_URL. Instala el Chromium que corresponde a la versión de Playwright.
e2e:
	cd frontend && npx playwright install chromium && npx playwright test --config ../e2e/playwright.config.ts

# Comprobación visual sin red: capturas en e2e/capturas (ignorada por git). Requiere la app con el servidor falso de OpenRouter.
# En otra terminal antes: make app-visual
app-visual:
	$(PY) scripts/app_visual.py

e2e-visual:
	cd frontend && npx playwright install chromium && VISUAL=1 npx playwright test --config ../e2e/playwright.config.ts comprobacion-visual

fingerprints:
	$(PY) scripts/compute_reference_fingerprints.py

fixtures:
	$(PY) scripts/dump_api_fixtures.py

fake-or:
	$(PY) scripts/fake_openrouter.py --port 8765

# H6: detector de anti-patrones de Impeccable sobre el código y sobre cada ruta (con el servidor de desarrollo levantado)
design-check:
	npx impeccable detect frontend/src --json > coord/reviews/detect_src.json
	while read r; do npx impeccable detect "http://localhost:$${PORT:-5173}$$r" || exit $$?; done < frontend/design-routes.txt

.PHONY: install dev build app app-visual test e2e e2e-visual fingerprints fixtures fake-or design-check
