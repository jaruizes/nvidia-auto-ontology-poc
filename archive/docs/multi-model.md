# Multi-model ontology discovery

Run from the root with Docker Compose >= 2.24.4, Python 3.10+, Git, and an NVIDIA API key. No UI interaction or pre-existing NovaRetail setup required.

```sh
export NVIDIA_API_KEY=nvapi-...
make experiment
# Full 2x2 creation/update matrix, both query models at each checkpoint:
make experiment-matrix
# Custom single run:
experiments/.venv/bin/python experiments/run.py --creation light --update super --query both --repeats 3
make experiment-report
```

Each run creates an isolated source database (same deterministic seed) and semantic store, uses unique project/network names and generated credentials, and binds only the gateway to loopback port 13000 (override with --port). It never modifies the existing baseline or submodule configuration. Runs are sequential. Successful runs stop containers, keep volumes and artifacts; failed runs retain containers for debugging. Do not publish runs/ because it includes secrets, raw samples and traces. Use Docker project names from the run directory to inspect logs or remove volumes explicitly. The NVIDIA key is required as an environment variable, not a command-line parameter.

## Experimental controls

Creation and update use independent reasoning models; the query backend is recreated with its own reasoning model at each checkpoint. Non-reasoning, embeddings, reranking, NVIDIA version, seed, questions and delta are fixed. The update adds a single support_cases table and 600 deterministic rows, with a declared CRM FK; it does not reset existing terms. This measures incremental discovery, not full recompilation or updates to existing terms. No manual definitions are injected. The scheduler is disabled after each successful checkpoint to freeze compilation during queries.

The 2x2 matrix includes light/light, light/super, super/light, super/super. Both query models are run at both checkpoints. Compare existing questions and update-only questions separately. Use repeated independent matrix runs to estimate variation in compilation; --repeats repeats queries only. A matching numeric answer does not prove correct SQL semantics. Manual-review cases (ambiguity and missing ROAS inputs) are excluded from automated accuracy. Errors count against accuracy. Inspect SQL and explanations in raw result JSON.

## Artifacts

experiments/runs/<run>/ contains manifest, create.zip and update.zip (Ossie with ontology and mapping), structural collection counts, compilation status/duration and per-model results (expected SQL scalar, returned scalar, raw answer, SQL, latency). summary.csv aggregates pass/fail/error/manual_review and accuracy by phase, model and question subset. Structural counts are top-level collections only; they are not a validated relationship precision/recall score.

Uses v1.3.0 authenticated gateway: Better Auth email sign-in, PUT /api/configurations/semantic-compilation, GET /api/semantic-compilation/status, POST /api/model/export, and stateless POST /api/chat/completions SSE. Gold SQL runs separately against the source, never sent to the agent. The API response shape, automatic login, compilation scheduling and actual model access require integration testing on a running stack. Unit tests cover SSE parsing and scalar comparison. No token usage/cost measurement is implemented. No claim of successful runtime validation.

If the agent returns an unexpected row format, inspect raw answer and extend scalar parser rather than treating prose as ground truth. If compilation fails, inspect ingestion logs for the isolated project. Model availability depends on the NVIDIA key.

## Recovery and offline visual report

For a run with complete initial evaluations and an existing source/semantic stack:

    make experiment-rescore RUN=mm-super-light-fc8bccaa
    make experiment-status RUN=mm-super-light-fc8bccaa
    make experiment-resume RUN=mm-super-light-fc8bccaa
    make experiment-dashboard
    open experiments/runs/dashboard.html

Rescore uses saved responses only and preserves original JSON backups. Resume is restricted to the post-initial-evaluation checkpoint: checks for the delta table before applying it, preserves the initial snapshot, and skips already recorded non-technical-error update answers. Existing running source containers and local env files required. No manual UI needed. The dashboard is offline, has run/phase/subset filters, score and latency cards, Ossie collection counts, and drill-down into SQL and answers. It excludes env files but contains business data. Readiness probes both services and retries transient HTTP errors; root cause of original 500 still requires logs. Unit and Docker integration validation pending.

## Persistent business environment

The [Business Lab](business-lab.md) is a separate long-lived environment (`make lab-start`), not an experimental run. Its UI uses port 3000 and operational PostgreSQL uses 5434; experiment UI defaults to 13000 and experiment databases remain private. Never seed or mutate the Business Lab as part of the multi-model runner.
