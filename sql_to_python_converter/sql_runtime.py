"""SQLite runtime helpers for the converter workflow."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Tuple

from sqlglot import parse


def get_project_root() -> Path:
    """Return the repository root (parent of the package directory)."""
    return Path(__file__).resolve().parent.parent


def read_sql_file(path: Path | str) -> str:
    """Load SQL content from disk."""
    sql_path = Path(path)
    with sql_path.open("r", encoding="utf-8") as file:
        return file.read()


def initialize_database(init_sql: str, db_path: str = "example.db") -> Tuple[sqlite3.Connection, sqlite3.Cursor]:
    """Initialize a SQLite database using the provided schema script."""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.executescript(init_sql)
    return conn, cursor


def run_sql_script(cursor: sqlite3.Cursor, sql_script: str) -> None:
    """Execute an arbitrary SQL script using the provided cursor."""
    cursor.executescript(sql_script)


def parse_sql_statements(sql_code: str):
    """Parse SQL script into statement ASTs using sqlglot."""
    return parse(sql_code)
