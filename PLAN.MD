# SQL → Python Converter Implementation Plan

## Context
- The current proof of concept (`sql-to-python-converter.py`) loops between litellm-based generation and strict dataframe validation against SQLite outputs built from `dummy_init.sql` and `dummy_analytics.sql`.
- Roadmap items from `README.md` focus on scale (sampling, chunking), automation (I/O detection), platform integration (Dataiku), and new “experimental” operating modes.
- The plan below scopes practical engineering steps, required dependencies, and acceptance criteria so each roadmap item can land as an incremental, verifiable change.

## Guiding Principles
- Preserve deterministic validation at every step; never relax equality checks without compensating diagnostics.
- Keep the main loop composable: each enhancement should come in as an optional strategy object or module so we can test it in isolation.
- Instrument everything (logs/metrics) to maintain observability as we add sampling, chunking, integrations, and additional modes.

---

## Phase 0 – Foundations (prerequisite for all roadmap items)
1. **Project structure & configuration**
   - Split the monolithic script into modules: `sql_runtime.py`, `llm_client.py`, `validator.py`, `strategies/`.
   - Introduce `pyproject.toml` with dependency pins (`litellm`, `sqlglot`, `pandas`, `numpy`, `pydantic`, `dataiku-api-client` when needed).
   - Add `.env` / `pydantic` settings loader for model name, API key, sampling toggles, Dataiku credentials.
   - Acceptance: `python -m sql_to_python_converter.cli --help` runs, no behaviour change compared to the PoC.

2. **Reusable test harness**
   - Build pytest suite that spins up the dummy SQLite DB, runs the converter in “single-attempt dry-run” mode, and asserts validation results.
   - Add golden input/output fixtures for regression.
   - Acceptance: CI workflow (GitHub Actions) runs tests on PRs.

3. **Observability & logging**
   - Replace ad-hoc prints with `structlog` or stdlib logging configured for console+file.
   - Emit structured events for sampling decisions, chunk boundary detection, validator failures.
   - Acceptance: enabling `LOG_LEVEL=DEBUG` surfaces detailed traces without code edits.

---

## Workstream A – Smart Sampling for Cost & Execution Time
**Goal:** make validation scalable on large datasets without losing correctness on edge cases.

1. **Metadata extraction**
   - Extend `validate_code` setup to record table cardinalities, unique keys, min/max stats by running lightweight SQL (`COUNT`, `MIN/MAX`, `DISTINCT COUNT` for join keys).
   - Persist stats in `.cache/table_stats.json` to reuse between runs.

2. **Sampling strategies**
   - Implement pluggable samplers under `strategies/sampling.py`.
     - `HeadSampler`: current behaviour (baseline).
     - `StratifiedSampler`: sample per value distribution of designated key columns (use quantiles, percentiles).
     - `CoverageSampler`: leverage SQLGlot AST to detect join/filter columns, guarantee at least one row per distinct combination.
   - Each sampler receives dataset stats + config (target size, randomness seed) and outputs concrete SQL sampling queries.

3. **LLM-assisted synthetic rows (optional)**
   - When stats reveal sparse joins, call a lightweight LLM prompt to propose additional synthetic rows that preserve filter predicates or enumerated categories.
   - Gate behind `ENABLE_SYNTHETIC_ROWS`.

4. **Validation**
   - Compare sampled validation outputs against full-run baselines on the dummy data to ensure equality.
   - Provide CLI flags `--sample-mode head|stratified|coverage|full`.

**Acceptance:** Converting a synthetic 10M-row dataset finishes under defined SLA using sampling, while still catching intentionally injected logic faults.

---

## Workstream B – Chunking / Sequential Code Construction
**Goal:** enable long SQL scripts to be processed incrementally with fallback strategies.

1. **SQL parsing & segmentation**
   - Use `sqlglot` to parse `dummy_analytics.sql` into statement objects; maintain ordering and dependencies (CTEs, temp tables).
   - Introduce a `ChunkPlanner` that groups statements by configurable size (number of statements, estimated complexity from AST depth).

2. **Chunk execution workflow**
   - Wrap existing loop so each chunk becomes a separate prompt/validation cycle.
   - Cache validated outputs for preceding chunks (persist to disk) and feed them as `inputs` for downstream chunks.
   - Track chunk status (success/fail/retry count) in `log/db.sqlite` for resuming partially completed runs.

3. **Fallback to query-by-query**
   - When a chunk exceeds retry budget, automatically split into single statements.
   - Provide CLI flag `--max-retries-per-chunk`, `--chunk-size`.

4. **User feedback**
   - Extend logs and CLI to show per-chunk progress, time spent, failure diagnostics.

**Acceptance:** On a mixed workload, successful chunks are skipped on rerun, failed chunks auto-split, and the final combined Python outputs remain identical to monolithic conversion.

---

## Workstream C – Automatic Input/Output Detection
**Goal:** stop relying on LLM guesses for dataset names.

1. **AST-driven detection**
   - Build `DatasetDetector` using `sqlglot` to collect all table references (FROM, JOIN, WITH) as inputs and final `INSERT INTO` / `CREATE TABLE` / final `SELECT` targets as outputs.
   - Resolve aliases and schema-qualified names; allow manual overrides through CLI (`--input foo,bar`, `--output baz`).

2. **Validation wiring**
   - Feed detected names directly into `validate_code` and to the LLM prompt (as ground truth), shortening prompt tokens and reducing hallucinations.

3. **Regression tests**
   - Create fixtures covering nested CTEs, temporary tables, views, self-joins, multiple outputs.

**Acceptance:** Detector matches ground truth on test suite and the LLM prompt no longer requests dataset names.

---

## Workstream D – Dataiku Integration
**Goal:** execute the workflow inside DSS with native datasets/recipes.

1. **Abstraction layer**
   - Create `io/adapters.py` with `SQLiteAdapter` (current), `DataikuAdapter`.
   - Each adapter exposes `list_inputs()`, `fetch_dataframe(name)`, `write_dataframe(name, df)`.

2. **Dataiku client**
   - Use `dataikuapi` to connect via API key/project key.
   - Map Dataiku datasets to pandas DataFrames, supporting managed folders for logs/code artifacts.

3. **Recipe generation**
   - When validation succeeds, optionally write Python code into a Dataiku “Python recipe” file and either create or update the recipe via API.

4. **Packaging**
   - Provide DSS plugin scaffolding (`custom-recipes/sql_to_python_converter`) that shells out to the converter CLI.

**Acceptance:** Demonstrate end-to-end flow inside a DSS sandbox project: select SQL dataset(s), run converter, inspect created Python recipe with validated code.

---

## Workstream E – Experimental Modes
1. **Strict replication vs. restructuration**
   - Introduce `Mode` enum.
   - `STRICT`: current behaviour.
   - `RESTRUCTURE`: adjust prompt to encourage simplification, run extra lint checks (e.g., `ruff`, `sqlfluff` for parity), allow slight column reorder but keep semantic equivalence verified via tolerance rules (e.g., sort columns before comparison, allow dtype normalization).

2. **Inference from I/O only**
   - Accept YAML spec describing inputs/outputs when SQL is unavailable.
   - Build a pipeline that profiles input DataFrames, asks the LLM to infer transformations, and validates against provided expected outputs (if available). Document as experimental because deterministic validation is weaker.

3. **Agentic workflow**
   - Embed LangGraph or similar orchestration where agents handle: planning, generation, validation analysis, and tool use (e.g., retrieving schema metadata).
   - Provide toggles to enable this path only for oversized scripts (e.g., token count > threshold).

**Acceptance:** Each mode is selectable via CLI flag and covered by integration tests on synthetic fixtures.

---

## Additional Suggestions (“stretch” roadmap additions)
1. **Caching & deduplication**
   - Persist LLM prompts/responses keyed by SQL chunk hash to avoid regeneration on reruns.
2. **Diff-aware diagnostics**
   - Convert dataframe diffs into natural-language summaries for faster LLM remediation rather than dumping raw pandas comparisons.
3. **Security & governance**
   - Implement PII-safe redaction in prompts/logs; add policy checks before sending SQL snippets to external APIs.
4. **Web dashboard**
   - Lightweight Streamlit or FastAPI UI to monitor conversion runs, inspect diagnostics, download generated code.
5. **Benchmark suite**
   - Curate public SQL benchmarks (TPC-H, SSB) to measure accuracy, runtime, and iteration count per feature branch.

---

## Milestones & Sequencing
1. **M1 – Foundations complete** (Phase 0 + basic tests) → enables parallel workstreams.
2. **M2 – Sampling + I/O detection** (Workstreams A & C) → core reliability/scale improvements.
3. **M3 – Chunking pipeline** (Workstream B) → required before agentic or restructuration modes.
4. **M4 – Dataiku adapter** (Workstream D) → unlocks enterprise integration.
5. **M5 – Experimental features & stretch goals** (Workstream E + suggestions) once baseline is stable.

Each milestone should produce a releasable CLI version and an accompanying demo notebook/log demonstrating success criteria.

