"""Generate Pydantic models from the JSON Schema of the Claude Code settings.

Usage:
    uv run python scripts/generate_settings_models.py
"""

import json
from pathlib import Path
import re
from typing import Any
from urllib.request import urlopen

import oxmodel


SCHEMA_URL = "https://json.schemastore.org/claude-code-settings.json"
OUTPUT_FILE = Path(__file__).parent.parent / "src" / "clawd_code_sdk" / "models" / "settings.py"

# A word containing a `<placeholder>` (like `~/.claude/projects/<sanitized-cwd>/`).
_PLACEHOLDER_WORD = re.compile(r"(?<![`\w])[^\s`]*<[A-Za-z][\w-]*>[^\s`]*")

FLAG_ONLY_EFFORT_LEVELS = ["max"]
"""Effort levels the flag settings layer takes but a settings file doesn't.

SchemaStore describes the settings *file*, where ``max`` is not accepted (session-only). This
SDK only sends ``ClaudeCodeSettings`` to the flag layer (``apply_flag_settings``, ``--settings``),
whose ``effortLevel`` is ``EffortLevel`` including ``max`` (``applyFlagSettings`` in sdk.d.ts).
"""


def _quote_placeholders(text: str) -> str:
    """Wrap words with `<placeholder>`s into code spans.

    Rendered as Markdown (docs), a bare `<name>` is an HTML tag: the text disappears,
    `<title>` even swallows the rest of the page.
    """

    def quote(match: re.Match[str]) -> str:
        word = match.group().strip("'\"")  # quotes are replaced by the code span
        core = word.rstrip(".,;:)")
        return f"`{core}`{word[len(core) :]}"

    return _PLACEHOLDER_WORD.sub(quote, text)


def _quote_descriptions(node: object) -> None:
    """Apply `_quote_placeholders` to all descriptions of given schema (in place)."""
    if isinstance(node, dict):
        if isinstance(desc := node.get("description"), str):
            node["description"] = _quote_placeholders(desc)
        for value in node.values():
            _quote_descriptions(value)
    elif isinstance(node, list):
        for value in node:
            _quote_descriptions(value)


def _allow_flag_only_effort(schema: dict[str, Any]) -> None:
    """Add the flag-layer-only effort levels to ``effortLevel`` (see FLAG_ONLY_EFFORT_LEVELS)."""
    levels = schema["properties"]["effortLevel"]["enum"]
    levels += [level for level in FLAG_ONLY_EFFORT_LEVELS if level not in levels]


def main() -> None:
    """Download the schema and generate the models."""
    with urlopen(SCHEMA_URL) as response:
        schema = json.load(response)
    _quote_descriptions(schema)
    _allow_flag_only_effort(schema)
    generated = oxmodel.generate(
        schema,
        base_class="clawd_code_sdk.models.base.WireNameModel",
        class_name="ClaudeCodeSettings",
        line_length=100,
        snake_case=True,
    )
    for warning in generated.warnings:
        print(f"Warning: {warning}")
    # `WireNameModel` has the config for aliases: like in the hand-written models, `model_dump()`
    # gives field names, and `by_alias=True` what goes over the wire.
    alias_config = r"(, )?(validate_by_name=True, )?serialize_by_alias=True"
    code = re.sub(alias_config, "", generated.code)
    code = code.replace("    model_config = ConfigDict()\n\n", "")
    # `Sandbox` instead of `ClaudeCodeSettingsSandbox`
    code = re.sub(r"\bClaudeCodeSettings(?=[A-Z])", "", code)
    OUTPUT_FILE.write_text(code)


if __name__ == "__main__":
    main()
