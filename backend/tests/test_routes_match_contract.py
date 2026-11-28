from __future__ import annotations

from app.main import create_app
from tests.conftest import make_settings
from tests.contract import spec


def served_operations() -> dict[tuple[str, str], list[str]]:
    generated = create_app(make_settings()).openapi()["paths"]
    return {
        (path, method): sorted(code for code in op["responses"] if code.startswith("2"))
        for path, ops in generated.items()
        for method, op in ops.items()
    }


def declared_operations() -> dict[tuple[str, str], list[str]]:
    return {
        (path, method): sorted(code for code in op["responses"] if code.startswith("2"))
        for path, ops in spec()["paths"].items()
        for method, op in ops.items()
    }


def test_routes_are_exactly_the_contract() -> None:
    assert set(served_operations()) == set(declared_operations())


def test_success_status_codes_match_contract() -> None:
    assert served_operations() == declared_operations()
