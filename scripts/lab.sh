#!/bin/sh
# Persistent local environment; never delete or reseed an existing schema.
set -eu
cd "$(dirname "$0")/.."
case "${1:-}" in
 start)
  [ -f .env ] && [ -f infrastructure/auto-ontology.env ] || { echo "Run make setup and configure both env files first." >&2; exit 1; }
  sh scripts/ontology.sh check
  docker network inspect novaretail-network >/dev/null 2>&1 || docker network create novaretail-network >/dev/null
  docker compose up -d --wait postgres
  state=$(docker compose exec -T postgres psql -h 127.0.0.1 -X -qAt -v ON_ERROR_STOP=1 -U novaretail -d novaretail -c "
    SELECT CASE
      WHEN NOT EXISTS (SELECT 1 FROM pg_namespace WHERE nspname IN ('crm','ecommerce','pos','finance','inventory','marketing'))
       AND NOT EXISTS (SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname NOT IN ('pg_catalog','information_schema') AND n.nspname NOT LIKE 'pg_%' AND c.relkind IN ('r','p','v','m','f')) THEN 'empty'
      WHEN (SELECT count(*) FROM pg_namespace WHERE nspname IN ('crm','ecommerce','pos','finance','inventory','marketing'))=6
       AND to_regclass('crm.customers') IS NOT NULL AND to_regclass('ecommerce.orders') IS NOT NULL
       AND to_regclass('finance.invoices') IS NOT NULL AND to_regclass('pos.tickets') IS NOT NULL
       AND to_regclass('inventory.stock_levels') IS NOT NULL AND to_regclass('marketing.campaigns') IS NOT NULL THEN 'existing'
      ELSE 'unexpected' END")
  case "$state" in
    empty) echo "Fresh database: loading synthetic data once."; docker compose run --rm seed ;;
    existing) echo "Existing NovaRetail database: preserving all data and schemas." ;;
    *) echo "Unexpected or partial schema; refusing to seed. Inspect database manually." >&2; exit 1 ;;
  esac
  sh scripts/ontology.sh start
  echo "Business Lab started. NVIDIA: http://localhost:3000; PostgreSQL operational: localhost:5434 (default); semantic: localhost:5436 (default)."
  echo "Use make lab-status and make lab-compile; startup does not overwrite existing enrichment."
  ;;
 stop) sh scripts/ontology.sh stop; docker compose down ;;
 wipe)
  [ "${CONFIRM:-}" = "si" ] || { echo "Borra la base de NovaRetail, la ontología de NVIDIA y el registro de publicación. Repite con CONFIRM=si" >&2; exit 1; }
  sh scripts/ontology.sh wipe; docker compose down -v; rm -rf lab/registry
  echo "Todo borrado. make lab-start vuelve a sembrar NovaRetail y arranca NVIDIA vacío." ;;
 status) docker compose ps -a; sh scripts/ontology.sh status ;;
 sql) docker compose exec postgres psql -U novaretail -d novaretail ;;
 semantic-sql) sh scripts/ontology.sh sql ;;
 refresh) sh scripts/ontology.sh restart-ingestion ;;
 *) echo "Usage: $0 start|stop|wipe|status|sql|semantic-sql|refresh" >&2; exit 2 ;;
esac
