# PLAN2 – Focused Delivery Plan

This plan covers only the features the user wants to implement now. Sequencing is linear where necessary and parallel where possible.

## 1. Modularization Baseline
1.1 Create package skeleton `sql_to_python_converter/` with modules:
   - `sql_runtime.py`: DB setup, execution helpers.
   - `llm_client.py`: litellm wrapper, prompt builders.
   - `validator.py`: dataframe comparison + diagnostics.
   - `strategies/__init__.py`: placeholder for sampling/chunking extras.
1.2 Introduce `cli.py` entrypoint that wires modules together (no behavioural change).
1.3 Smoke-test existing flow via `python -m sql_to_python_converter.cli`.

## 2. Structured Logging
2.1 Add `logging` (stdlib) configured for console + rotating file handler under `logs/`.
2.2 Replace `print` calls with logger invocations + consistent event IDs.
2.3 Provide CLI/env controls for log level and file path.

## 3. Dataset Profiling Stats
3.1 Extend `validator/sql_runtime` to run lightweight queries per table (`COUNT(*)`, `MIN/MAX`, `COUNT(DISTINCT key)`).
3.2 Persist stats as JSON cache (`.cache/table_stats.json`) keyed by table name and checksum.
3.3 Expose stats to later strategies (chunking, detection) via dependency injection.

## 4. SQL Parsing & Chunk Planning
4.1 Pull in `sqlglot` and parse `dummy_analytics.sql` into ordered statement objects.
4.2 Build `ChunkPlanner` (under `strategies/chunking.py`) that:
   - Computes complexity scores (statement count, AST depth).
   - Groups statements by configurable `chunk_size` (default N statements or score threshold).
4.3 Store chunk metadata (start/end indexes, dependencies, stats snapshot) for downstream processing.

## 5. Chunk Execution Workflow
5.1 Wrap conversion loop so each chunk is processed sequentially:
   - Generate prompt per chunk.
   - Validate outputs limited to that chunk’s targets.
5.2 Cache successful chunk outputs (e.g., parquet in `.cache/chunks/`) and load them as `inputs` for later chunks.
5.3 Persist chunk run history (status, attempts, timestamps) in `cache/chunk_runs.json` for resume capability.

## 6. Retry & CLI Controls
6.1 Implement retry counters per chunk; when retries exceed budget, split chunk into single statements automatically.
6.2 Add CLI flags `--chunk-size` and `--max-retries-per-chunk`.
6.3 Ensure command-line help documents defaults and behaviour.

## 7. Enhanced User Feedback
7.1 Enrich logs with per-chunk progress messages (start, success, fail, retry).
7.2 Emit timing metrics and error summaries for CLI display after each run.
7.3 Optionally add a simple table output (text) summarizing chunk statuses.

## 8. Automatic Input/Output Detection
8.1 Implement `DatasetDetector` using `sqlglot` to extract input tables (FROM/JOIN/WITH) and outputs (INSERT/CREATE/SELECT).
8.2 Resolve aliases, schema-qualified names; allow manual overrides via CLI flags `--input`, `--output`.
8.3 Integrate detector so `validate_code` and prompts consume the detected names instead of LLM guesses.
8.4 Build regression tests covering nested CTEs, temp tables, multiple outputs.

## 9. Diff-Aware Diagnostics
9.1 Extend validator to translate dataframe differences into concise natural-language summaries (column mismatch, row counts, example divergent rows).
9.2 Feed summaries into error logs and the next LLM prompt alongside structured diff objects.
9.3 Add unit tests ensuring summaries highlight key discrepancies for numeric and string data.

## Exit Criteria
- CLI operates via modularized codebase with structured logging.
- Chunk planner + workflow handle multi-statement scripts with caching and retry controls.
- Dataset stats and automatic I/O detection power validation without manual input.
- Diff-aware diagnostics replace raw pandas dumps.
