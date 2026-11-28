"""Validates payloads against contracts/openapi.json, the same way contracts/validate.py does."""

from __future__ import annotations

import copy
import json
from functools import cache

from jsonschema import Draft202012Validator

from app.config import REPO_ROOT

CONTRACTS = REPO_ROOT / "contracts"


@cache
def spec() -> dict:
    return json.loads((CONTRACTS / "openapi.json").read_text(encoding="utf-8"))


@cache
def examples() -> dict:
    return json.loads((CONTRACTS / "examples.json").read_text(encoding="utf-8"))


def example(name: str):
    """A fresh copy, so a test editing it cannot leak into the next test."""
    return copy.deepcopy(examples()[name]["value"])


def assert_matches(schema_name: str, payload: object) -> None:
    validator = Draft202012Validator(
        {"$ref": f"#/components/schemas/{schema_name}", "components": spec()["components"]}
    )
    errors = [f"{list(e.absolute_path)}: {e.message}" for e in validator.iter_errors(payload)]
    assert not errors, f"{schema_name} contract violation: {errors}"


def assert_list_of(schema_name: str, payload: object) -> None:
    assert isinstance(payload, list)
    for item in payload:
        assert_matches(schema_name, item)


def assert_error(response, code: str, status: int) -> None:
    assert response.status_code == status
    body = response.json()
    assert_matches("Error", body)
    assert body["error"]["code"] == code
    assert body["error"]["request_id"] == response.headers["x-request-id"]
