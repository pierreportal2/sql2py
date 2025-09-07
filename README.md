# sql2py

converts sql queries to pandas code using an llm. includes validation to check the output matches.

## the idea

give it sql, get python. then run both on test data to verify they produce the same result. if not, feed the diff back to the llm and iterate.

## install

```bash
pip install -e .
```

set `OPENAI_API_KEY` or `ANTHROPIC_API_KEY`.

## usage

```python
from sql_to_python_converter import convert_sql

sql = """
SELECT customer_id, SUM(amount) as total
FROM orders
GROUP BY customer_id
HAVING SUM(amount) > 1000
"""

python_code = convert_sql(sql)
```

cli:
```bash
python -m sql_to_python_converter convert input.sql -o output.py
```

## validation

```bash
python -m sql_to_python_converter convert input.sql --validate --db-connection "sqlite:///test.db"
```

runs both versions and compares output.

## limitations

- complex stored procs need manual work
- db-specific functions might not translate
- big queries can hit context limits

## why

had a bunch of legacy sql at work that needed migrating. got tired of doing it manually.
