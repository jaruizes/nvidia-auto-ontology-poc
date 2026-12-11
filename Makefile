.PHONY: setup data-start data-seed data-validate ontology-start ontology-check ontology-stop ontology-logs ontology-status ontology-version start stop
setup:
	sh scripts/ontology.sh setup
data-start:
	docker network inspect novaretail-network >/dev/null 2>&1 || docker network create novaretail-network
	docker compose up -d --wait postgres
data-seed: data-start
	docker compose run --rm seed
data-validate:
	docker compose exec -T postgres psql -U novaretail -d novaretail -v ON_ERROR_STOP=1 < data/validate.sql
ontology-check:
	sh scripts/ontology.sh check
ontology-start: data-start
	sh scripts/ontology.sh start
ontology-stop:
	sh scripts/ontology.sh stop
ontology-logs:
	sh scripts/ontology.sh logs
ontology-status:
	sh scripts/ontology.sh status
ontology-version:
	sh scripts/ontology.sh version
start: ontology-start
stop: ontology-stop
	docker compose down

.PHONY: experiment-deps experiment experiment-matrix experiment-report experiment-test
experiment-deps:
	python3 -m venv experiments/.venv
	experiments/.venv/bin/pip install -r experiments/requirements.txt
experiment: experiment-deps
	experiments/.venv/bin/python experiments/run.py
experiment-matrix: experiment-deps
	experiments/.venv/bin/python experiments/run.py --matrix
experiment-report: experiment-deps
	experiments/.venv/bin/python experiments/run.py --report-only
experiment-test: experiment-deps
	cd experiments && .venv/bin/python -m unittest test_run.py test_ontology_analysis.py

.PHONY: experiment-rescore experiment-resume experiment-status experiment-dashboard
experiment-rescore: experiment-deps
	experiments/.venv/bin/python experiments/run.py --rescore "$(RUN)"
experiment-resume: experiment-deps
	experiments/.venv/bin/python experiments/run.py --resume "$(RUN)"
experiment-status: experiment-deps
	experiments/.venv/bin/python experiments/run.py --status "$(RUN)"
experiment-dashboard: experiment-report

.PHONY: experiment-paired-matrix knowledge-evaluate ontology-diff
experiment-paired-matrix: experiment-deps
	experiments/.venv/bin/python experiments/run.py --paired-matrix
knowledge-evaluate: experiment-deps
	experiments/.venv/bin/python experiments/ontology_analysis.py
ontology-diff: experiment-deps
	experiments/.venv/bin/python experiments/ontology_analysis.py "$(FROM)" "$(TO)"

# Persistent Business Lab; independent of mm-* experiment projects.
.PHONY: lab-start lab-stop lab-status lab-sql lab-semantic-sql lab-logs lab-refresh lab-compile lab-ask lab-export lab-semantic-status
lab-start:
	sh scripts/lab.sh start
lab-stop:
	sh scripts/lab.sh stop
lab-status:
	sh scripts/lab.sh status
lab-sql:
	sh scripts/lab.sh sql
lab-semantic-sql:
	sh scripts/lab.sh semantic-sql
lab-logs:
	sh scripts/ontology.sh logs
lab-refresh:
	sh scripts/lab.sh refresh
lab-compile: experiment-deps
	experiments/.venv/bin/python scripts/lab_client.py compile
lab-semantic-status: experiment-deps
	experiments/.venv/bin/python scripts/lab_client.py status
lab-ask: experiment-deps
	experiments/.venv/bin/python scripts/lab_client.py ask
lab-export: experiment-deps
	experiments/.venv/bin/python scripts/lab_client.py export

# Knowledge Value Benchmark (separate kv-* projects)
.PHONY: benchmark-deps benchmark-test benchmark-raw benchmark-documented benchmark-semantic-layer benchmark-ossie benchmark-ontology benchmark-all benchmark-dashboard
benchmark-deps: experiment-deps
	experiments/.venv/bin/pip install -r benchmarks/requirements.txt
benchmark-test: benchmark-deps
	experiments/.venv/bin/python -m unittest discover -s benchmarks -p 'test_*.py'
benchmark-raw benchmark-documented benchmark-semantic-layer benchmark-ossie benchmark-ontology benchmark-all: benchmark-deps
	experiments/.venv/bin/python benchmarks/runner.py --strategy $(@:benchmark-%=%) $(BENCHMARK_ARGS)
benchmark-dashboard: benchmark-deps
	experiments/.venv/bin/python benchmarks/runner.py --report-only

# Curated knowledge and local business workspace.
.PHONY: knowledge-plan knowledge-enrich workspace-deps workspace-migrate workspace-start workspace-test benchmark-enriched
knowledge-plan: experiment-deps
	experiments/.venv/bin/python enrichment/cli.py
knowledge-enrich: experiment-deps
	experiments/.venv/bin/python enrichment/cli.py --apply
workspace-deps: experiment-deps
	experiments/.venv/bin/pip install -r applications/workspace/requirements.txt
workspace-migrate:
	docker compose exec -T postgres psql -X -U novaretail -d novaretail -v ON_ERROR_STOP=1 --single-transaction < applications/workspace/migration.sql
workspace-start: workspace-deps workspace-migrate
	experiments/.venv/bin/python -m uvicorn applications.workspace.server:app --host 127.0.0.1 --port 14200
workspace-test: workspace-deps
	experiments/.venv/bin/python -m unittest discover -s enrichment -p 'test_*.py'
benchmark-enriched: benchmark-deps
	experiments/.venv/bin/python benchmarks/runner.py --strategy enriched $(BENCHMARK_ARGS)
