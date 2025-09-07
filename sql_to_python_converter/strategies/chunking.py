"""SQL chunk planning utilities."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import List

from sqlglot import Expression

logger = logging.getLogger(__name__)


@dataclass
class Chunk:
    """Represents a chunk of SQL statements."""

    statements: List[Expression]
    start_index: int
    end_index: int
    complexity: int


@dataclass
class ChunkPlannerConfig:
    """Configuration for chunk planning."""

    chunk_size: int = 5
    complexity_threshold: int = 50


def estimate_complexity(statement: Expression) -> int:
    """Heuristic complexity score based on AST depth and node count."""
    return statement.depth + len(list(statement.walk()))


def build_chunks(statements: List[Expression], config: ChunkPlannerConfig) -> List[Chunk]:
    """Group SQL statements into chunks."""
    chunks: List[Chunk] = []
    current_chunk: List[Expression] = []
    current_complexity = 0
    chunk_start = 0

    for idx, stmt in enumerate(statements):
        stmt_complexity = estimate_complexity(stmt)
        logger.debug("Statement %d complexity=%d", idx, stmt_complexity)
        if (
            len(current_chunk) >= config.chunk_size
            or (current_complexity + stmt_complexity) > config.complexity_threshold
        ):
            chunks.append(
                Chunk(
                    statements=current_chunk,
                    start_index=chunk_start,
                    end_index=chunk_start + len(current_chunk) - 1,
                    complexity=current_complexity,
                )
            )
            current_chunk = []
            current_complexity = 0
            chunk_start = idx

        current_chunk.append(stmt)
        current_complexity += stmt_complexity

    if current_chunk:
        chunks.append(
            Chunk(
                statements=current_chunk,
                start_index=chunk_start,
                end_index=chunk_start + len(current_chunk) - 1,
                complexity=current_complexity,
            )
        )

    logger.info("Chunk planner created %d chunks", len(chunks))
    return chunks
