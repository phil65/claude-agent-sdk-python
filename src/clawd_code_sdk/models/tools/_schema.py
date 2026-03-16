"""JSON Schema generation helpers for tool input TypedDicts."""

from __future__ import annotations

import functools
from typing import Any

from pydantic import TypeAdapter


@functools.cache
def input_schema_for(td: type[Any]) -> dict[str, Any]:
    """Generate a JSON Schema dict from a TypedDict class."""
    return TypeAdapter(td).json_schema()
