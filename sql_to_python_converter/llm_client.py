"""LLM client wrapper functions."""

from __future__ import annotations

import json
from typing import Any, Dict, Optional

from litellm import completion


def call_llm(
    prompt: str,
    *,
    model: str = "gpt-4.1",
    api_key: Optional[str] = None,
    response_format: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Call the configured LLM and return the parsed JSON content."""
    response = completion(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        response_format=response_format or {"type": "json_object"},
        api_key=api_key or "",
    )
    content = response.choices[0].message["content"]
    return json.loads(content)
