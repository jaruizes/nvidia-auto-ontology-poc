# NVIDIA Auto-Ontology PoC — NovaRetail

A synthetic retail company for studying enterprise knowledge, NVIDIA Auto-Ontology and Apache Ossie. Two complementary environments share the same source schema and seed implementation, but **not** the same live data or semantic stores.

| | Business Lab | Experiment Lab |
|---|---|---|
| Purpose | Persistent operational and analytical demo | Reproducible model comparisons |
| Start | make lab-start | make experiment / experiment-paired-matrix |
| Operational SQL | localhost:5434 | private Docker network |
| NVIDIA UI | localhost:3000 | localhost:13000 |
| Semantic PostgreSQL | localhost:5436 | private Docker network |
| Lifecycle | stays running until stopped | cleaned up after successful run |
| Data | seed once, then evolve | isolated deterministic seed |

## Quick start: Business Lab

Requires Git, Make, Docker Compose >=2.24.4 and NVIDIA developer API key.

```sh
make setup
# Edit .env and infrastructure/auto-ontology.env.
# Match CONNECTION_STRINGS password to READER_PASSWORD (URL encode).
make lab-start
make lab-status
make lab-compile
```

Open http://localhost:3000 and log in using the admin credentials in infrastructure/auto-ontology.env. The lab seeds only an empty source database; it refuses a partial/unexpected schema and preserves existing data. The original source project and NVIDIA project are reused. Existing configuration and volumes remain intact.

### SQL vs natural language on the same live data

```sh
make lab-sql
# In psql: SELECT count(*) FROM ecommerce.products;
# In another terminal:
make lab-ask QUESTION="How many products are registered in the ecommerce system?"
```

Use DataGrip with localhost:5434, database novaretail, user ontology_reader and READER_PASSWORD from .env for read-only inspection. The owner novaretail uses POSTGRES_PASSWORD. NVIDIA reads the same live database through novaretail-db:5432. The CLI returns the answer, generated SQL and result rows, not a second fabricated calculation. You can run the exact SQL in DataGrip and compare to an independently written business query.

See [Business Lab guide](docs/business-lab.md) for all commands, diagram, credentials, lifecycle and future operational applications. See [deployment guide](docs/deployment.md) for pinned upstream and networking.

## Experiment Lab

```sh
export NVIDIA_API_KEY="nvapi-..."
make experiment-test
make experiment
# Optional: make experiment-paired-matrix
make knowledge-evaluate
make experiment-dashboard
open experiments/runs/dashboard.html
```

Independent mm-* projects do not modify Business Lab. The paired matrix is experimental and needs runtime validation. See [experiment guide](docs/multi-model.md), [PoC explained](docs/poc-explained.md) and [ontology vs deterministic SQL](docs/ontology-vs-deterministic.md).

## Domains and dataset

| Schema | Tables |
|---|---|
| crm | customers, customer_identities, loyalty_members |
| ecommerce | users, products, orders, order_items, payments, refunds |
| pos | shops, articles, tickets, ticket_lines, ticket_returns |
| finance | invoices, invoice_lines, credit_notes, credit_note_lines, item_costs |
| inventory | stock_items, warehouses, stock_levels, stock_movements, purchase_orders |
| marketing | campaigns, promotions, campaign_redemptions |

DATA_SCALE=1–10. Default 2,500 customers, 15,000 orders, 35,000 tickets, 2,500 products. Data is fictional, amounts EUR, simplified VAT 21%, dates 2025–2026 with subsequent settlements possible in 2027. Different identifiers, missing cross-schema foreign keys, gross/net amounts, drafts, cancelled orders, anonymous purchases and missing advertising spend intentionally challenge semantic discovery. Stock is a simplified independent snapshot. See [business rules](docs/business-rules.md); do not ingest these during the automatic discovery experiment.

## Lifecycle and safety

`make lab-stop` removes containers without deleting volumes. `make lab-start` resumes data and native semantic store. `make data-seed` is a destructive explicit rebuild of the six schemas; never run it on a lab with changes you intend to retain. No public database ports. Never commit env files, exported sensitive data or native dumps. The local Business Workspace is available; production-grade authentication, domain services and reconciliation remain future phases.

## Knowledge Value Benchmark
Compare the same reference LLM with raw schema, business documentation, traditional SQL semantic views and portable Ossie context, plus the native NVIDIA agent. 50 questions, isolated kv-* deployment, SQL evidence and offline dashboard. The enriched native scenario is now available.
```sh
export NVIDIA_API_KEY="nvapi-..."
make benchmark-test
make benchmark-all BENCHMARK_ARGS="--limit 2"
make benchmark-all
open benchmarks/results/dashboard.html
```
See [Knowledge Value Benchmark](docs/knowledge-value-benchmark.md). No changes to the persistent Business Lab.

## Human knowledge enrichment and Business Workspace
```sh
make lab-start
make knowledge-plan
make knowledge-enrich
make workspace-start
# Open http://localhost:14200
```
The enrichment is explicit, versioned and uses NVIDIA APIs; it snapshots Ossie before and after and disables scheduled compilation. No automatic certification or native graph-edge mutation. The workspace uses the existing operational database and provides live SQL KPIs, customers, pending orders, support and a native NVIDIA copilot. See [enrichment and workspace guide](docs/enrichment-workspace.md). To compare the automatic and enriched ontology on the same isolated dataset, run `make benchmark-all` (now six strategies; 300 evaluations).
