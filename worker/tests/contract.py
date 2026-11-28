"""jsonschema check against contracts/openapi.json, rooted the same way as contracts/validate.py."""

from __future__ import annotations

import json

from conftest import CONTRACT
from jsonschema import Draft202012Validator

_SPEC = json.loads(CONTRACT.read_text(encoding="utf-8"))


def validate(schema_name: str, value: object) -> None:
    schema = {"$ref": f"#/components/schemas/{schema_name}", "components": _SPEC["components"]}
    Draft202012Validator(schema).validate(value)


def message_types(schema_name: str) -> set[str]:
    return set(_SPEC["components"]["schemas"][schema_name]["discriminator"]["mapping"])
