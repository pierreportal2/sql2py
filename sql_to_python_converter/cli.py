"""Command-line entrypoint implementing chunked SQL to Python conversion."""

from __future__ import annotations

import argparse
import json
import logging
import os
from pathlib import Path
from typing import Dict, List, TYPE_CHECKING, Any
import time

from sqlglot import Expression

from .llm_client import call_llm
from .logging_utils import setup_logging
from .sql_runtime import get_project_root, initialize_database, parse_sql_statements, read_sql_file
from .strategies.chunking import ChunkPlannerConfig, build_chunks
from .validator import ValidationResult, validate_code

if TYPE_CHECKING:
    import pandas

BASE_PROMPT = """
You are LLM SQL to Python converter, you will be given one or multipe SQL queries and you will convert it to Python code (Python version 3.11.9) using only pandas & numpy Python framework to replicate the SQL logic.
You should threat input tables as already existing pandas dataframes, to access those dataframe you should use the 'inputs' python dictionnary with the key with the same name as the SQL tables.
The resulting output datasets should be exactly the same as the outputs of the SQL query, keep in mind those datasets will be validated by comparing the SQL dataset converted into pandas dataframe and the resulting dataset from the python code. Do not change name of the columns.
You should return a JSON object in the following format, python_code is a string containing the python code, input_datasets and output_datasets are lists of strings containing the names of the input and output datasets, note is a string containing any additional information you want to provide :
    {'input_datasets': [...],
     'output_datasets': [...],
     'python_code': '...',
     'note': '...'
    }
"""

START_PROMPT = f"""
{BASE_PROMPT}
Here is the SQL code to convert to Python :
"""

ERROR_PROMPT_TEMPLATE = """
{ENRICHED_START_PROMPT}

You have previously failed to correctly convert this SQL code, here is the generated Python code that has failed :

{llm_result}

Here is the error diagnostic :

{error_diagnostic}
"""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="SQL to Python converter CLI")
    parser.add_argument("--model", default=os.getenv("LLM_MODEL", "gpt-4.1"), help="LLM model name")
    parser.add_argument("--api-key", default=os.getenv("LLM_API_KEY", ""), help="API key for the LLM provider")
    parser.add_argument("--db-path", default="example.db", help="SQLite database path (use :memory: for temp)")
    parser.add_argument("--log-file", default="log.txt", help="Log file location")
    parser.add_argument("--log-level", default=os.getenv("LOG_LEVEL", "INFO"), help="Logging level (INFO, DEBUG, ...)")
    parser.add_argument("--generated-file", default="generated_code.py", help="Output path for generated python")
    parser.add_argument(
        "--chunk-size",
        type=int,
        default=int(os.getenv("CHUNK_SIZE", "0")),
        help="Number of SQL statements per chunk (0 = entire file).",
    )
    parser.add_argument(
        "--chunk-complexity-threshold",
        type=int,
        default=int(os.getenv("CHUNK_COMPLEXITY_THRESHOLD", "200")),
        help="Max complexity score per chunk before splitting.",
    )
    parser.add_argument(
        "--max-retries-per-chunk",
        type=int,
        default=int(os.getenv("MAX_RETRIES_PER_CHUNK", "50")),
        help="Retry budget before splitting chunk into single statements.",
    )
    return parser.parse_args()


def statements_to_sql_text(statements: List[Expression]) -> str:
    """Convert a list of sqlglot statements back to SQL text."""
    sql_parts = [stmt.sql(dialect="sqlite") for stmt in statements if stmt is not None]
    if not sql_parts:
        return ""
    return ";\n".join(sql_parts) + ";"


def execute_statements(cursor, statements: List[Expression]) -> None:
    """Execute a list of statements sequentially."""
    sql_text = statements_to_sql_text(statements)
    if sql_text.strip():
        cursor.executescript(sql_text)


def remove_db_file(db_file: Path | None) -> None:
    if db_file and db_file.exists():
        db_file.unlink()


def main() -> None:
    args = parse_args()
    base_dir = get_project_root()
    log_path = (base_dir / args.log_file).resolve()
    setup_logging(log_path, args.log_level)
    logger = logging.getLogger(__name__)

    logger.info("Starting SQL-to-Python conversion run | model=%s", args.model)

    dummy_init_sql = read_sql_file(base_dir / "dummy_init.sql")
    dummy_analytics_sql = read_sql_file(base_dir / "dummy_analytics.sql")
    statements = list(parse_sql_statements(dummy_analytics_sql))

    chunk_size = args.chunk_size if args.chunk_size > 0 else len(statements)
    chunk_config = ChunkPlannerConfig(chunk_size=chunk_size, complexity_threshold=args.chunk_complexity_threshold)
    chunks = build_chunks(statements, chunk_config)
    logger.info("Planned %d chunk(s) from %d SQL statements.", len(chunks), len(statements))

    chunk_cache_dir = base_dir / ".cache" / "chunks"
    chunk_cache_dir.mkdir(parents=True, exist_ok=True)

    downstream_inputs: Dict[str, "pandas.DataFrame"] = {}
    generated_chunks: List[str] = []
    chunk_results: List[Dict[str, Any]] = []

    db_target: str
    db_file_path: Path | None = None
    if args.db_path == ":memory:":
        db_target = ":memory:"
    else:
        db_file_path = (base_dir / args.db_path).resolve()
        db_target = str(db_file_path)

    def prepare_database(prefix_count: int):
        remove_db_file(db_file_path)
        conn, cursor = initialize_database(dummy_init_sql, db_path=db_target)
        if prefix_count > 0:
            execute_statements(cursor, statements[:prefix_count])
        return conn, cursor

    def persist_chunk_outputs(label: str, outputs: Dict[str, "pandas.DataFrame"]) -> None:
        if not outputs:
            return
        chunk_dir = chunk_cache_dir / f"chunk_{label}"
        chunk_dir.mkdir(parents=True, exist_ok=True)
        for name, df in outputs.items():
            output_path = chunk_dir / f"{name}.csv"
            df.to_csv(output_path, index=False)

    def persist_chunk_metadata(label: str, content: Dict, attempts: int) -> None:
        metadata = {
            "chunk": label,
            "attempts": attempts,
            "input_datasets": content.get("input_datasets", []),
            "output_datasets": content.get("output_datasets", []),
            "note": content.get("note"),
        }
        metadata_path = chunk_cache_dir / f"chunk_{label}.json"
        metadata_path.write_text(json.dumps(metadata, indent=2))

    def record_chunk_result(label: str, status: str, attempts: int, duration: float, message: str = "") -> None:
        chunk_results.append(
            {
                "chunk": label,
                "status": status,
                "attempts": attempts,
                "duration": duration,
                "message": message,
            }
        )

    def process_statements(start_index: int, stmts: List[Expression]) -> None:
        nonlocal downstream_inputs
        chunk_label = f"{start_index}_{start_index + len(stmts) - 1}"
        chunk_sql = statements_to_sql_text(stmts)
        llm_prompt = BASE_PROMPT + chunk_sql
        attempt = 1

        while True:
            conn, cursor = prepare_database(start_index)
            logger.info("Processing chunk %s | attempt %d", chunk_label, attempt)
            chunk_start_time = time.perf_counter()
            content = call_llm(llm_prompt, model=args.model, api_key=args.api_key)
            logger.debug("Chunk %s LLM response: %s", chunk_label, json.dumps(content, indent=2))
            try:
                result: ValidationResult = validate_code(
                    content["python_code"],
                    content["input_datasets"],
                    content["output_datasets"],
                    cursor,
                    chunk_sql,
                    preloaded_inputs=downstream_inputs,
                )
            finally:
                conn.close()

            if result.is_valid:
                logger.info("Chunk %s validated successfully.", chunk_label)
                python_outputs = result.python_outputs or {}
                downstream_inputs.update({k: v.copy() for k, v in python_outputs.items()})
                persist_chunk_outputs(chunk_label, python_outputs)
                persist_chunk_metadata(chunk_label, content, attempt)
                generated_chunks.append(f"# Chunk {chunk_label}\n{content['python_code']}")
                record_chunk_result(chunk_label, "success", attempt, time.perf_counter() - chunk_start_time)
                break

            error_str = result.error
            logger.warning("Chunk %s failed attempt %d | error=%s", chunk_label, attempt, error_str)
            attempt += 1
            if attempt > args.max_retries_per_chunk:
                if len(stmts) == 1:
                    record_chunk_result(
                        chunk_label,
                        "failed",
                        attempt - 1,
                        time.perf_counter() - chunk_start_time,
                        "Retry budget exceeded",
                    )
                    raise RuntimeError(f"Chunk {chunk_label} exceeded retry budget.")
                logger.info("Splitting chunk %s into single statements due to repeated failures.", chunk_label)
                record_chunk_result(
                    chunk_label,
                    "split",
                    attempt - 1,
                    time.perf_counter() - chunk_start_time,
                    "Retry budget exceeded, splitting",
                )
                for offset, stmt in enumerate(stmts):
                    process_statements(start_index + offset, [stmt])
                return

            llm_prompt = ERROR_PROMPT_TEMPLATE.format(
                ENRICHED_START_PROMPT=START_PROMPT + chunk_sql,
                llm_result=json.dumps(content, indent=2),
                error_diagnostic=error_str,
            )

    for chunk in chunks:
        process_statements(chunk.start_index, chunk.statements)

    if chunk_results:
        logger.info("Chunk summary:")
        for entry in chunk_results:
            logger.info(
                "chunk=%s status=%s attempts=%d duration=%.2fs %s",
                entry["chunk"],
                entry["status"],
                entry["attempts"],
                entry["duration"],
                entry["message"] or "",
            )

    generated_path = base_dir / args.generated_file
    with generated_path.open("w", encoding="utf-8") as file:
        file.write("\n\n".join(generated_chunks))

    logger.info("Generated python code stored at %s", generated_path)


if __name__ == "__main__":
    main()
