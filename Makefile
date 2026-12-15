# NovaRetail: casos de uso de ontologías con NVIDIA Auto-Ontology v1.4.0.
# Un único entorno persistente (Business Lab). Ver README.md.
PY := .venv/bin/python
COMPOSE_LAB := docker compose
MIGRATIONS := use-cases/07-ciclo-de-vida/migrations
MCP_URL := http://127.0.0.1:3003
NVIDIA_TAG := v1.4.0

.PHONY: help setup deps test
help:
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | sed 's/:.*## /\t/' | sort
setup: ## Inicializa submódulo NVIDIA, red Docker y ficheros de configuración
	sh scripts/ontology.sh setup
deps: .venv/.installed
.venv/.installed: requirements.txt
	python3 -m venv .venv
	.venv/bin/pip install -q -r requirements.txt
	touch $@
test: deps ## Tests sin Docker ni NVIDIA
	$(PY) -m unittest discover -s tests

# --- Entorno ---------------------------------------------------------------
.PHONY: lab-wipe lab-start lab-stop lab-status lab-sql lab-semantic-sql lab-logs lab-refresh lab-compile lab-ask lab-coverage lab-export mcp-start data-seed data-validate
lab-start: ## Arranca NovaRetail + NVIDIA (siembra datos solo si la base está vacía)
	sh scripts/lab.sh start
lab-stop: ## Para contenedores sin borrar volúmenes
	sh scripts/lab.sh stop
lab-status:
	sh scripts/lab.sh status
lab-sql: ## psql sobre la base operacional
	sh scripts/lab.sh sql
lab-semantic-sql: ## psql sobre el almacén semántico de NVIDIA (solo inspección)
	sh scripts/lab.sh semantic-sql
lab-logs:
	sh scripts/ontology.sh logs
lab-wipe: ## Empieza de cero: borra datos, ontología de NVIDIA y publicaciones (make lab-wipe CONFIRM=si)
	CONFIRM=$(CONFIRM) sh scripts/lab.sh wipe
lab-refresh: ## Reinicia la ingesta para que NVIDIA vea cambios de esquema
	sh scripts/lab.sh refresh
lab-compile: deps ## Lanza la compilación semántica y espera a que termine
	$(PY) scripts/lab_client.py compile
lab-ask: deps ## Pregunta libre: make lab-ask QUESTION="..."
	$(PY) scripts/lab_client.py ask
lab-coverage: deps ## Cobertura semántica de una pregunta: make lab-coverage QUESTION="..."
	$(PY) scripts/lab_client.py coverage
lab-export: deps ## Exporta la ontología en formato Ossie
	$(PY) scripts/lab_client.py export
mcp-start: ## Servidor MCP oficial de NVIDIA en $(MCP_URL)/mcp (en primer plano)
	AUTO_ONTOLOGY_API_URL=http://localhost:3000 AUTO_ONTOLOGY_MCP_HOST=127.0.0.1 AUTO_ONTOLOGY_MCP_PUBLIC_URL=$(MCP_URL) \
	uvx --from "git+https://github.com/NVIDIA/auto-ontology.git@$(NVIDIA_TAG)#subdirectory=mcp" auto-ontology-mcp
data-seed: ## DESTRUCTIVO: reconstruye los seis esquemas desde cero
	docker network inspect novaretail-network >/dev/null 2>&1 || docker network create novaretail-network
	$(COMPOSE_LAB) up -d --wait postgres
	$(COMPOSE_LAB) run --rm seed
data-validate:
	$(COMPOSE_LAB) exec -T postgres psql -U novaretail -d novaretail -v ON_ERROR_STOP=1 < data/validate.sql

# --- Casos de uso ------------------------------------------------------------
.PHONY: case-evidence case-ask
case-evidence: deps ## Evidencia SQL determinista de un caso: make case-evidence CASE=1
	$(PY) scripts/case.py evidence $(CASE)
case-ask: deps ## Evidencia + preguntas al agente NVIDIA: make case-ask CASE=1 [REPEAT=3]
	$(PY) scripts/case.py ask $(CASE) $(if $(REPEAT),--repeat $(REPEAT))

# --- Conocimiento curado y ciclo de vida (caso 7) ---------------------------------
.PHONY: knowledge-plan knowledge-apply knowledge-certify knowledge-bridges knowledge-bridges-apply knowledge-bridges-undo lifecycle-snapshot lifecycle-diff lifecycle-drift lifecycle-migrate lifecycle-rollback
knowledge-plan: deps ## Qué cambiaría en NVIDIA: make knowledge-plan VERSION=1.0.0
	$(PY) knowledge/cli.py $(if $(VERSION),--version $(VERSION))
knowledge-apply: deps ## Aplica una versión del contrato, sin certificar
	$(PY) knowledge/cli.py --apply $(if $(VERSION),--version $(VERSION))
knowledge-certify: deps ## Aplica y certifica (decisión humana tras revisar)
	$(PY) knowledge/cli.py --apply --certify $(if $(VERSION),--version $(VERSION))
knowledge-bridges: deps ## Plan de los puentes curados como FK semánticas (no escribe)
	$(PY) knowledge/bridges.py $(if $(VERSION),--version $(VERSION))
knowledge-bridges-apply: deps ## Importa los puentes en NVIDIA (con copia de antes)
	$(PY) knowledge/bridges.py --apply $(if $(VERSION),--version $(VERSION))
knowledge-bridges-undo: deps ## Restaura el modelo de antes: make knowledge-bridges-undo DIR=lab/knowledge/...-bridges-v1.0.0
	$(PY) knowledge/bridges.py --undo $(DIR)
lifecycle-snapshot: deps ## make lifecycle-snapshot LABEL=t0-draft
	$(PY) scripts/lifecycle.py snapshot $(LABEL)
lifecycle-diff: deps ## make lifecycle-diff A=t0-draft B=t1-certified
	$(PY) scripts/lifecycle.py diff $(A) $(B)
lifecycle-drift: deps ## Deriva entre NVIDIA, contrato y fuente: make lifecycle-drift VERSION=1.1.0
	$(PY) scripts/lifecycle.py drift $(if $(VERSION),--version $(VERSION))
lifecycle-migrate: ## Cambia la fuente: make lifecycle-migrate VERSION=1.1.0 | 1.3.0
	$(COMPOSE_LAB) exec -T postgres psql -X -U novaretail -d novaretail -v ON_ERROR_STOP=1 --single-transaction < $(wildcard $(MIGRATIONS)/$(VERSION)-*.up.sql)
lifecycle-rollback: ## Deshace una migración: make lifecycle-rollback VERSION=1.3.0 | 1.1.0
	$(COMPOSE_LAB) exec -T postgres psql -X -U novaretail -d novaretail -v ON_ERROR_STOP=1 --single-transaction < $(wildcard $(MIGRATIONS)/$(VERSION)-*.down.sql)

# --- Apache Ossie (caso 8) ---------------------------------------------------
.PHONY: ossie-tools ossie-publish ossie-roundtrip
ossie-tools: ## Descarga los conversores oficiales de Ossie (fijados)
	sh scripts/ossie.sh tools
ossie-publish: deps ## Publica el contrato como Ossie y lo valida: make ossie-publish VERSION=1.0.0
	VERSION=$(VERSION) sh scripts/ossie.sh publish
ossie-roundtrip: deps ## Ida y vuelta por Snowflake y NVIDIA, con informe de pérdidas
	sh scripts/ossie.sh roundtrip

# --- App de negocio y pipeline de cambio -----------------------------------------
.PHONY: app-start app-publish app-change app-rollback app-reset app-status
app-start: deps ## App de negocio en http://localhost:14300 (KNOWLEDGE_SOURCE=nvidia para leer de NVIDIA)
	@echo "Copiloto de campañas en http://localhost:14300"
	$(PY) -m uvicorn server:app --app-dir applications/campaign-copilot --host 127.0.0.1 --port 14300
app-publish: deps ## Publica una versión verificada: make app-publish VERSION=1.0.0
	$(PY) scripts/evolve.py publish --version $(VERSION)
app-change: deps ## Cambia el modelo SQL y publica la ontología nueva: make app-change VERSION=1.1.0
	$(PY) scripts/evolve.py change --version $(VERSION)
app-rollback: deps ## Deshace un cambio: make app-rollback VERSION=1.1.0
	$(PY) scripts/evolve.py rollback --version $(VERSION)
app-reset: deps ## Vuelve a la versión 1.0.0 (fuente y ontología) para repetir la demo
	$(PY) scripts/evolve.py reset
app-status: deps ## Versión publicada y últimos eventos del pipeline
	$(PY) scripts/evolve.py status

# --- Demo visual ---------------------------------------------------------------
.PHONY: demo-data demo
demo-data: deps ## Regenera los datos de la demo (evidencia, respuestas guardadas, Ossie)
	$(PY) scripts/demo_data.py
demo: ## Demo visual en http://localhost:14200 (funciona sin NVIDIA ni base de datos)
	@echo "Demo en http://localhost:14200"
	cd applications/demo && python3 -m http.server 14200 --bind 127.0.0.1
