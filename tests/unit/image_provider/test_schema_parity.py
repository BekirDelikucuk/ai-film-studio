import json
from pathlib import Path

import pytest

from ai_film_studio.image_provider.domain.models import (
    ImageApproval,
    ImageBindingManifest,
    ImageCandidate,
    ImageRequest,
)


@pytest.mark.parametrize(
    ("name", "model"),
    [
        ("image-request", ImageRequest),
        ("image-candidate", ImageCandidate),
        ("image-approval", ImageApproval),
        ("image-binding-manifest", ImageBindingManifest),
    ],
)
def test_public_document_schema_matches_model(name, model):
    contracts = Path(__file__).resolve().parents[3] / "specs/003-local-image-provider/contracts"
    approved = json.loads((contracts / f"{name}.schema.json").read_bytes())
    generated = model.model_json_schema()

    def normalize(schema):
        if "$ref" in schema:
            return normalize(generated["$defs"][schema["$ref"].rsplit("/", 1)[-1]])
        result = {
            key: value
            for key, value in schema.items()
            if key
            not in {
                "$schema",
                "$defs",
                "title",
            }
        }
        if "const" in result or "enum" in result:
            result.pop("type", None)
        if "required" in result:
            result["required"] = sorted(result["required"])
        if "properties" in result:
            result["properties"] = {
                key: normalize(value) for key, value in result["properties"].items()
            }
        if "items" in result:
            result["items"] = normalize(result["items"])
        if "anyOf" in result:
            result["anyOf"] = sorted(
                (normalize(item) for item in result["anyOf"]),
                key=lambda item: item.get("type", ""),
            )
        return result

    assert normalize(approved) == normalize(generated)
