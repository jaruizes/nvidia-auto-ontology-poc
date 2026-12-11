#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
root=$(pwd)
upstream="$root/infrastructure/auto-ontology"
envfile="$root/infrastructure/auto-ontology.env"
pin=25318762ed36b717b4d87a6826e09ea42fccef3f
compose() {
  docker compose --project-name novaretail-ontology --env-file "$envfile" -f "$upstream/docker-compose.yml" -f "$root/infrastructure/auto-ontology.override.yaml" "$@"
}
case "${1:-}" in
 setup)
  git submodule update --init --recursive
  [ -f .env ] || cp .env.example .env
  if [ ! -f "$envfile" ]; then
    (umask 077; cp infrastructure/auto-ontology.env.example "$envfile")
  fi
  docker network inspect novaretail-network >/dev/null 2>&1 || docker network create novaretail-network >/dev/null
  echo "Configure .env and infrastructure/auto-ontology.env before starting."
  ;;
 version)
  git -C "$upstream" rev-parse HEAD
  ;;
 start|check)
  [ "$(git -C "$upstream" rev-parse HEAD)" = "$pin" ] || { echo "Unexpected upstream revision; run make setup" >&2; exit 1; }
  [ -f "$envfile" ] || { echo "Run make setup" >&2; exit 1; }
  if grep -q CHANGE_ME "$envfile"; then echo "Replace CHANGE_ME values in $envfile" >&2; exit 1; fi
  # The upstream Compose explicitly reads .env relative to its own directory.
  # Copy the local configuration there; it is ignored by upstream Git.
  (umask 077; cp "$envfile" "$upstream/.env")
  if [ "$1" = check ]; then compose config --quiet; else
    compose config --quiet
    compose up -d --build
  fi
  ;;
 stop) compose down ;;
 logs) compose logs -f ;;
 status) compose ps -a ;;
 sql) compose exec postgres psql -U postgres -d auto_ontology ;;
 restart-ingestion) compose restart ingestion-service ;;
 *) echo "Usage: $0 setup|version|start|check|stop|logs|status|sql|restart-ingestion" >&2; exit 2 ;;
esac
