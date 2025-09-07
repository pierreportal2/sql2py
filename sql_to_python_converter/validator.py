"""Validation helpers for comparing SQL and Python outputs."""

from __future__ import annotations

import logging
import traceback
from dataclasses import dataclass
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from .sql_runtime import run_sql_script

logger = logging.getLogger(__name__)


@dataclass
class ValidationResult:
    is_valid: bool
    error: str
    python_outputs: Optional[Dict[str, pd.DataFrame]] = None


def compare_df_dtypes(df1: pd.DataFrame, df2: pd.DataFrame) -> str:
    """Compare dataframe dtypes and return human-readable report."""
    dtype_mismatches = []
    for col in df1.columns:
        if col in df2.columns and df1[col].dtype != df2[col].dtype:
            dtype_mismatches.append((col, df1[col].dtype, df2[col].dtype))
    if dtype_mismatches:
        mismatch_str = "\n".join(
            [f"Column '{col}': df1 dtype {dtype1}, df2 dtype {dtype2}" for col, dtype1, dtype2 in dtype_mismatches]
        )
        return mismatch_str
    return "DataFrames have the same shape and dtypes."


def validate_code(
    python_code: str,
    input_datasets: List[str],
    output_datasets: List[str],
    cursor,
    analytics_sql: str,
    preloaded_inputs: Optional[Dict[str, pd.DataFrame]] = None,
) -> ValidationResult:
    """Validate LLM-generated Python code by comparing SQL vs Python outputs."""
    outputs: Dict[str, pd.DataFrame] = {}
    inputs: Dict[str, pd.DataFrame] = {}
    error_str = ""

    for input_table in input_datasets:
        inputs[input_table] = pd.read_sql_query(f"SELECT * FROM {input_table}", cursor.connection)

    if preloaded_inputs:
        for name, df in preloaded_inputs.items():
            inputs.setdefault(name, df.copy())

    logger.debug("Input datasets loaded: %s", list(inputs.keys()))

    run_sql_script(cursor, analytics_sql)

    for output_table in output_datasets:
        outputs[output_table] = pd.read_sql_query(f"SELECT * FROM {output_table}", cursor.connection)

    logger.debug("Output datasets retrieved: %s", list(outputs.keys()))

    exec_context = {"inputs": inputs}
    try:
        exec(python_code, exec_context)
    except Exception:
        error_str = "Python code is invalid, an error occurred:\n" + str(traceback.format_exc())
        logger.exception("Python execution failed.")
        return ValidationResult(False, error_str)

    logger.debug("Execution context keys: %s", list(exec_context.keys()))

    python_outputs: Dict[str, pd.DataFrame] = {}

    for output_name, output_df in outputs.items():
        logger.debug("Validating output dataset '%s'", output_name)
        python_output = exec_context.get(output_name)
        if python_output is None:
            error_str += f"\nPython output dataset '{output_name}' is missing from execution context.\n"
            logger.error("Output '%s' missing from execution context.", output_name)
            continue
        output_df = output_df.round(6)
        python_output = python_output.round(6)
        output_df = output_df.replace({None: np.nan})
        python_output = python_output.replace({None: np.nan})
        output_df = output_df.reset_index(drop=True)
        python_output = python_output.reset_index(drop=True)
        if not output_df.equals(python_output):
            col_diff_sql_not_py = output_df.columns.difference(python_output.columns)
            col_diff_py_not_sql = python_output.columns.difference(output_df.columns)
            if len(col_diff_sql_not_py) or len(col_diff_py_not_sql):
                error_str += f"""\n
                    Column mismatch for output dataset {output_name}:
                    Columns in SQL but not in Python : {col_diff_sql_not_py.tolist()}
                    Columns in Python but not in SQL : {col_diff_py_not_sql.tolist()}
                \n"""
            else:
                mismatches = output_df != python_output

                error_str += f"""\n
                    Equality error between SQL and Python output dataset {output_name}:
                    SQL OUTPUT HEAD :
                    {output_df.head()}
                    PYTHON OUTPUT HEAD :
                    {python_output.head()}
                    Dtype comparison:
                    {compare_df_dtypes(output_df, python_output)}
                    Element-wise comparison:
                    {output_df == python_output}
                    Differences:   
                    {output_df.compare(python_output)}
                    Highlight mismatches:
                    {output_df[mismatches.any(axis=1)]}
                    {python_output[mismatches.any(axis=1)]}
                \n"""
        else:
            python_outputs[output_name] = python_output.copy()

    if len(error_str) > 0:
        logger.error("Validation failed:\n%s", error_str)
        return ValidationResult(False, error_str)

    return ValidationResult(True, "", python_outputs)
