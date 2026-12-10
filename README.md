# NVIDIA Auto-Ontology PoC — NovaRetail

Step 1: a reproducible synthetic retail source database for experiments with NVIDIA Auto-Ontology and Apache Ossie. No NVIDIA API key is needed yet.

## Start

Requires Docker Compose v2.

```sh
cp .env.example .env
# Change both local passwords in .env
docker network inspect novaretail-network >/dev/null 2>&1 || docker network create novaretail-network
docker compose up -d --wait postgres
docker compose run --rm seed
docker compose exec postgres psql -U novaretail -d novaretail -c '\dt *.*'
```

The seed command atomically rebuilds the six source schemas. **Use only this disposable PoC database**; rerunning deletes prior data in those schemas. Set DATA_SCALE=1 (default) through 10 in .env; scale 10 yields 25,000 customers, 150,000 online orders and 350,000 tickets. Product and store counts stay fixed. All data is fictional; amounts are EUR, simplified VAT is 21%. The transaction dates span 2025–2026, with subsequent settlement/return dates potentially in early 2027. This is a fixed synthetic scenario, not live data.

Connect NVIDIA later using a read-only role: host localhost, port 5434 (or POSTGRES_PORT), database novaretail, user ontology_reader, password READER_PASSWORD. From Docker Desktop containers use host.docker.internal; on Linux configure a host gateway or shared network. Do not expose the database publicly.

## Domains

| Schema | Tables |
|---|---|
| crm | customers, customer_identities, loyalty_members |
| ecommerce | users, products, orders, order_items, payments, refunds |
| pos | shops, articles, tickets, ticket_lines, ticket_returns |
| finance | invoices, invoice_lines, credit_notes, credit_note_lines, item_costs |
| inventory | stock_items, warehouses, stock_levels, stock_movements, purchase_orders |
| marketing | campaigns, promotions, campaign_redemptions |

The source schemas deliberately use different identifiers, missing cross-schema foreign keys, gross and net amounts, multiple payment rows, different transaction dates, pending and cancelled orders, draft invoices, anonymous store purchases and returns. Marketing has no advertising spend. Inventory is a simplified independent snapshot rather than a fully reconciled stock ledger.

The generator uses deterministic PostgreSQL set-based SQL rather than Python/Faker to avoid extra dependencies. Names are synthetic labels. It does not simulate a complete ERP or detailed customer behavior. See docs/business-rules.md for the withheld reference semantics; do not ingest this document during the initial automatic discovery experiment.

## Verify

```sh
docker compose exec -T postgres psql -U novaretail -d novaretail -v ON_ERROR_STOP=1 < data/validate.sql
docker compose exec -T postgres psql -U novaretail -d novaretail < data/reference-queries.sql
```

Stop with `docker compose down`. Use `docker compose down -v` only if you intend to delete the disposable dataset.

Next phases: automatic ontology discovery, human review, Ossie export/import and semantic regression tests. Not implemented in step 1.

## Step 2: NVIDIA Auto-Ontology

See [deployment guide](docs/deployment.md). Run `make setup`, configure both environment files, then `make data-seed` (only on first run or intentional reset), `make ontology-check` and `make ontology-start`. The pinned upstream submodule is v1.3.0.

## Multi-model discovery

Run `make experiment` (or `make experiment-matrix`) with `NVIDIA_API_KEY` exported. See [experiment guide](docs/multi-model.md) for isolated headless setup, evaluation, and comparison.
