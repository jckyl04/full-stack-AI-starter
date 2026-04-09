#!/usr/bin/env python3
"""
Generate TypeScript interfaces from shared Pydantic v2 schemas.


Output:
    frontend/src/types/api.ts

This script is the bridge that ensures end-to-end type safety between the
Python backend and the TypeScript frontend. Run it whenever shared/schemas.py
changes, or it is automatically run during the frontend Docker build.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# Allow importing shared package from the project root
ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from shared.schemas import (  # noqa: E402
    AnalysisResult,
    AnalyzeRequest,
    AnalyzeResponse,
    HealthResponse,
    JobListResponse,
    JobResponse,
    JobStatus,
    LabelScore,
)

OUTPUT_FILE = ROOT / "frontend" / "src" / "types" / "api.ts"

# Helpers

JSON_TO_TS: dict[str, str] = {
    "string": "string",
    "number": "number",
    "integer": "number",
    "boolean": "boolean",
    "null": "null",
}


def json_type_to_ts(prop: dict | bool, defs: dict) -> str:
    """Recursively resolve a JSON Schema property to a TypeScript type string."""
    if not isinstance(prop, dict):
        return "unknown"
    if "$ref" in prop:
        ref_name = prop["$ref"].split("/")[-1]
        return ref_name

    prop_type = prop.get("type")
    any_of = prop.get("anyOf")

    if any_of:
        parts = [json_type_to_ts(p, defs) for p in any_of]
        return " | ".join(parts)

    if prop_type == "array":
        items = prop.get("items", {})
        return f"{json_type_to_ts(items, defs)}[]"

    if prop_type == "object":
        additional = prop.get("additionalProperties")
        if additional:
            value_type = json_type_to_ts(additional, defs)
            return f"Record<string, {value_type}>"
        return "Record<string, unknown>"

    if isinstance(prop_type, list):
        return " | ".join(JSON_TO_TS.get(t, "unknown") for t in prop_type)

    return JSON_TO_TS.get(prop_type or "", "unknown")


def render_interface(name: str, schema: dict, defs: dict) -> str:
    """Render a single TypeScript interface from a JSON Schema object."""
    lines: list[str] = []
    description = schema.get("description") or schema.get("title", "")
    if description:
        lines.append(f"/** {description} */")

    lines.append(f"export interface {name} {{")
    required_fields = set(schema.get("required", []))
    properties = schema.get("properties", {})

    for field_name, prop in properties.items():
        desc = prop.get("description", "")
        if desc:
            lines.append(f"  /** {desc} */")
        ts_type = json_type_to_ts(prop, defs)
        optional = "" if field_name in required_fields else "?"
        lines.append(f"  {field_name}{optional}: {ts_type};")

    lines.append("}")
    return "\n".join(lines)


def render_enum(name: str, schema: dict) -> str:
    """Render a TypeScript string union type for an enum schema."""
    values = schema.get("enum", [])
    union = " | ".join(f'"{v}"' for v in values)
    description = schema.get("description", schema.get("title", ""))
    lines = []
    if description:
        lines.append(f"/** {description} */")
    lines.append(f"export type {name} = {union};")
    return "\n".join(lines)


# Main

import enum as _enum

# Top-level enums (not Pydantic BaseModel — handled separately)
ENUM_MODELS = [JobStatus]

# Pydantic BaseModel subclasses
PYDANTIC_MODELS = [
    LabelScore,
    AnalysisResult,
    AnalyzeRequest,
    AnalyzeResponse,
    JobResponse,
    JobListResponse,
    HealthResponse,
]


def generate() -> str:
    header = """\
// AUTO-GENERATED — do not edit by hand.
// Re-generate with: python scripts/generate_types.py
// Source of truth: shared/schemas.py
"""
    blocks: list[str] = [header]

    # Emit top-level enums first (they are string unions in TypeScript)
    for enum_cls in ENUM_MODELS:
        values = [e.value for e in enum_cls]  # type: ignore[attr-defined]
        union = " | ".join(f'"{v}"' for v in values)
        blocks.append(f"export type {enum_cls.__name__} = {union};")

    # Collect all $defs across all Pydantic schemas so cross-refs resolve correctly
    all_defs: dict = {}
    all_schemas: dict[str, dict] = {}

    for model in PYDANTIC_MODELS:
        schema = model.model_json_schema()
        all_defs.update(schema.get("$defs", {}))
        all_schemas[model.__name__] = schema

    # Render $defs first (shared sub-schemas like LabelScore)
    rendered_defs: set[str] = set()
    enum_names = {e.__name__ for e in ENUM_MODELS}

    for def_name, def_schema in all_defs.items():
        if def_name in rendered_defs or def_name in enum_names:
            continue
        if "enum" in def_schema:
            blocks.append(render_enum(def_name, def_schema))
        elif def_schema.get("type") == "object" or "properties" in def_schema:
            blocks.append(render_interface(def_name, def_schema, all_defs))
        rendered_defs.add(def_name)

    # Render top-level Pydantic models
    for model in PYDANTIC_MODELS:
        name = model.__name__
        schema = all_schemas[name]
        if name in rendered_defs or name in enum_names:
            continue  # already emitted as a $def or enum
        if "enum" in schema:
            blocks.append(render_enum(name, schema))
        elif schema.get("type") == "object" or "properties" in schema:
            blocks.append(render_interface(name, schema, all_defs))

    return "\n\n".join(blocks) + "\n"


if __name__ == "__main__":
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    ts_content = generate()
    OUTPUT_FILE.write_text(ts_content)
    print(f"Generated {OUTPUT_FILE.relative_to(ROOT)}")
    print(f"  {len(ts_content.splitlines())} lines written")
