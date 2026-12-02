"""Offline verification for the approved storyboard JSON Schema contracts."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from referencing.exceptions import Unresolvable

CONTRACTS = Path(__file__).resolve().parents[3] / "specs/002-storyboard-engine/contracts"
BASE_URL = "https://ai-film-studio.invalid/schemas/storyboard/1.0/"
COMPANIONS = {
    "sources.schema.json",
    "accepted-stages.schema.json",
    "publication-intent.schema.json",
    "failed-recovery.schema.json",
}
SCHEMAS = {
    path.name: json.loads(path.read_text(encoding="utf-8-sig"))
    for path in sorted(CONTRACTS.glob("*.schema.json"))
}


@pytest.fixture
def registry() -> Registry:
    return Registry().with_resources(
        (schema["$id"], Resource.from_contents(schema)) for schema in SCHEMAS.values()
    )


def test_all_companion_schemas_are_registered(registry: Registry) -> None:
    assert len(registry) >= 28
    for filename in COMPANIONS:
        registry.resolver().lookup(BASE_URL + filename)


def references(value: Any) -> Iterator[str]:
    if isinstance(value, dict):
        if "$ref" in value:
            yield value["$ref"]
        for child in value.values():
            yield from references(child)
    elif isinstance(value, list):
        for child in value:
            yield from references(child)


@pytest.mark.parametrize("filename", SCHEMAS)
def test_schema_and_local_references(filename: str, registry: Registry) -> None:
    schema = SCHEMAS[filename]
    assert schema["$id"] == BASE_URL + filename
    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    Draft202012Validator.check_schema(schema)
    resolver = registry.resolver(base_uri=schema["$id"])
    for reference in references(schema):
        resolver.lookup(reference)


def test_registry_rejects_remote_references(registry: Registry) -> None:
    with pytest.raises(Unresolvable):
        registry.resolver().lookup("https://example.invalid/missing.schema.json")


@pytest.mark.parametrize(
    ("reference", "valid"),
    [
        (".storyboard/stages/exec-id/manifest.json", True),
        ("creative/revisions/rev-id/sources.json", True),
        ("../manifest.json", False),
        (".storyboard/stages/../manifest.json", False),
        (".storyboard//manifest.json", False),
        ("/manifest.json", False),
        ("c:/manifest.json", False),
    ],
)
def test_companion_references_are_relative(registry: Registry, reference: str, valid: bool) -> None:
    validator = Draft202012Validator(SCHEMAS["accepted-stages.schema.json"], registry=registry)
    execution_id = "exec-" + "a" * 32
    instance = {
        "schema_version": "1.0",
        "execution_id": execution_id,
        "stages": [
            {
                "stage_id": "outline",
                "source_execution_id": execution_id,
                "artifact_reference": reference,
                "generation_key_sha256": "b" * 64,
                "content_sha256": "c" * 64,
            }
        ],
    }
    assert validator.is_valid(instance) is valid
