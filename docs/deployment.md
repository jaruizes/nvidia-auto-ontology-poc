# Step 2 — NVIDIA Auto-Ontology

Pinned upstream: [v1.3.0](https://github.com/NVIDIA/auto-ontology/releases/tag/v1.3.0), commit `25318762ed36b717b4d87a6826e09ea42fccef3f`. Git submodule, no fork. Requires Git, Make, Docker Compose >= 2.24.4, and an NVIDIA API key from https://build.nvidia.com/. Model inference is remote; no local NVIDIA GPU is required. Native Apple Silicon image builds have not been tested.

## First run

```sh
make setup
# Edit .env (NovaRetail passwords).
# Edit infrastructure/auto-ontology.env (all CHANGE_ME values).
make data-seed
make data-validate
make ontology-check
make ontology-start
make ontology-status
```

Set the connection string password to the same READER_PASSWORD used during data-seed (URL-encode reserved characters). Use a distinct password for the internal semantic database. Generate AUTH_SECRET with openssl rand -hex 32. The source database is accessed as ontology_reader, not the database owner. The configuration is copied to the submodule's ignored .env because the upstream compose explicitly uses it. Never commit either local env file. The default model key is inherited by all four roles; embeddings and reranking have dedicated model settings.

Open http://localhost:3000 and log in with the configured admin credentials. Check Discovery / All Data for the six NovaRetail schemas; enable Semantic Compilation in Settings and wait until ready, or run make lab-compile. Do not feed docs/business-rules.md to the automatic discovery experiment. The ingestion service runs at startup. Ask a basic question (number of products) before the financial cases. Record the pinned revision and export the initial model if the UI offers Ossie export in this release; otherwise inspect the release's API before implementing export. The Business Lab supports automated export via make lab-export; import is a later phase.

## Networking and lifecycle

Two separate Compose projects share the external novaretail-network. Only backend and ingestion join that network; internal pgvector remains private. The source is reachable as novaretail-db:5432; the source host port defaults to 5434 (loopback only). UI and pgAdmin bind to loopback; backend and ingestion have no published ports. The native semantic PostgreSQL is exposed on loopback port 5436 (SEMANTIC_DB_PORT), for inspection only. Its private DNS alias ontology-db avoids ambiguity with the operational postgres service. The override uses Compose !reset and !override to replace rather than append port mappings.

make start starts existing data and ontology, never reseeds automatically. On a fresh database run make data-seed first. make stop stops both stacks without deleting volumes. make ontology-stop only stops ontology. make ontology-logs follows logs. make ontology-version prints the exact upstream revision.

If the UI is unavailable, inspect make ontology-status and make ontology-logs, especially the two migration jobs. Upstream v1.3.0 uses fixed container names; stop any unrelated conflicting upstream stack first. No MCP service is present in the official v1.3.0 Compose; MCP is not deployed in this step.

## Verification status

Upstream tag, commit, Compose service names and env template were inspected. Runtime build, migration, ingestion and semantic compilation have not been executed in this session. The make ontology-check target validates merged Compose syntax locally without printing credentials.

## Persistent Business Lab

Prefer `make lab-start` for a long-lived environment: it seeds only an empty source database, preserves existing data, and exposes both databases locally. See [Business Lab guide](business-lab.md). Experiments remain isolated and use port 13000. `make lab-stop` preserves volumes.
