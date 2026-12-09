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
