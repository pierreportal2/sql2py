import sqlglot
from sql_to_python_converter.sql_runtime import parse_sql_statements, read_sql_file, get_project_root
from sql_to_python_converter.strategies.chunking import build_chunks, ChunkPlannerConfig


def test_chunking_creates_chunks():
    base = get_project_root()
    sql_code = read_sql_file(base / 'dummy_analytics.sql')
    statements = parse_sql_statements(sql_code)
    config = ChunkPlannerConfig(chunk_size=2, complexity_threshold=200)
    chunks = build_chunks(statements, config)
    assert len(chunks) >= 1
    total_statements = sum(len(chunk.statements) for chunk in chunks)
    assert total_statements == len(statements)
    assert chunks[0].start_index == 0
    assert chunks[-1].end_index == len(statements) - 1
