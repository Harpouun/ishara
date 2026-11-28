"""Validate the contract: openapi.json is a valid OpenAPI 3.1 document and every entry
in examples.json satisfies the schema it names.

Run from the repo root:  python contracts/validate.py
Needs:                   pip install jsonschema openapi-spec-validator
Exit code 0 = contract consistent; 1 = at least one problem (printed).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator
from openapi_spec_validator import validate as validate_spec

HERE = Path(__file__).resolve().parent


def main() -> int:
    spec = json.loads((HERE / "openapi.json").read_text(encoding="utf-8"))
    examples = json.loads((HERE / "examples.json").read_text(encoding="utf-8"))

    validate_spec(spec)
    schemas = spec["components"]["schemas"]
    problems: list[str] = []

    for name, entry in examples.items():
        if name.startswith("_"):
            continue
        schema_name = entry.get("schema")
        if schema_name not in schemas:
            problems.append(f"{name}: unknown schema '{schema_name}'")
            continue
        # Root the $ref inside a document that carries the components, so internal refs resolve.
        validator = Draft202012Validator(
            {"$ref": f"#/components/schemas/{schema_name}", "components": spec["components"]}
        )
        for err in validator.iter_errors(entry["value"]):
            path = "/".join(str(p) for p in err.absolute_path) or "<root>"
            problems.append(f"{name} -> {schema_name} at {path}: {err.message}")

    if problems:
        print("\n".join(problems))
        return 1
    print(f"contract ok: openapi.json valid, {sum(1 for k in examples if not k.startswith('_'))} examples valid")
    return 0


if __name__ == "__main__":
    sys.exit(main())
