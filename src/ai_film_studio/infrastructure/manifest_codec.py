"""Strict bounded JSON serialization for persistent render jobs."""

import json
import re
from decimal import DecimalException
from typing import Any

from pydantic import ValidationError

from ai_film_studio.domain.errors import ManifestError
from ai_film_studio.domain.render_job import RenderJob

MAX_MANIFEST_BYTES = 4 * 1024 * 1024

_JOB_ID_PATTERN = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")

_RESERVED_NAMES = frozenset(
    {
        "con",
        "prn",
        "aux",
        "nul",
        *(f"com{i}" for i in range(1, 10)),
        *(f"lpt{i}" for i in range(1, 10)),
    }
)


def validate_job_id(job_id: str) -> str:
    """Require a canonical safe local directory identifier."""

    if (
        not isinstance(job_id, str)
        or _JOB_ID_PATTERN.fullmatch(job_id) is None
        or job_id in _RESERVED_NAMES
    ):
        raise ManifestError("Invalid persistent job identifier.")

    return job_id


def _unique_json_object(
    pairs: list[tuple[str, Any]],
) -> dict[str, Any]:
    """Reject duplicate JSON object keys."""

    result: dict[str, Any] = {}

    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")

        result[key] = value

    return result


def _reject_json_constant(value: str) -> None:
    """Reject nonstandard numeric constants."""

    raise ValueError(f"Unsupported JSON constant: {value}")


def validate_snapshot(job: RenderJob) -> RenderJob:
    """Revalidate an immutable domain snapshot."""

    if not isinstance(job, RenderJob):
        raise ManifestError("Expected a RenderJob snapshot.")

    try:
        validated = RenderJob.model_validate(job)

        validate_job_id(validated.job_id)

        return validated

    except (
        ValidationError,
        ValueError,
        TypeError,
        OverflowError,
        RecursionError,
        DecimalException,
    ) as exc:
        raise ManifestError("Invalid render job snapshot.") from exc


def encode_manifest(job: RenderJob) -> bytes:
    """Serialize a validated job into bounded UTF-8 JSON."""

    validated = validate_snapshot(job)

    try:
        payload = json.dumps(
            validated.model_dump(mode="json"),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )

        content = (payload + "\n").encode("utf-8")

    except (
        ValueError,
        TypeError,
        UnicodeError,
        OverflowError,
        RecursionError,
        DecimalException,
    ) as exc:
        raise ManifestError("Cannot serialize render job manifest.") from exc

    if not 0 < len(content) <= MAX_MANIFEST_BYTES:
        raise ManifestError("Manifest exceeds supported size.")

    return content


def decode_manifest(
    content: bytes,
    *,
    expected_job_id: str,
) -> RenderJob:
    """Decode strict JSON and verify the requested job identity."""

    validate_job_id(expected_job_id)

    if not isinstance(content, bytes):
        raise ManifestError("Manifest content must be bytes.")

    if not 0 < len(content) <= MAX_MANIFEST_BYTES:
        raise ManifestError("Invalid manifest content size.")

    try:
        payload = json.loads(
            content.decode("utf-8"),
            object_pairs_hook=_unique_json_object,
            parse_constant=_reject_json_constant,
        )

        if not isinstance(payload, dict):
            raise ValueError("Expected a JSON object.")

        job = RenderJob.model_validate(payload)

    except (
        ValueError,
        TypeError,
        UnicodeError,
        OverflowError,
        RecursionError,
        DecimalException,
        ValidationError,
    ) as exc:
        raise ManifestError("Invalid render job manifest.") from exc

    if job.job_id != expected_job_id:
        raise ManifestError("Manifest job identity mismatch.")

    return job
