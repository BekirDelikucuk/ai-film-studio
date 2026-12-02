"""Verified reuse indexes for accepted storyboard stage results."""

import logging
from datetime import UTC, datetime
from hashlib import sha256

from pydantic import ValidationError

from ai_film_studio.storyboard.application.operational_records import (
    AcceptedStage,
    CacheIndex,
    GenerationIdentity,
)
from ai_film_studio.storyboard.domain.errors import (
    CreativeValidationError,
    PersistenceError,
    ProtectedOutputError,
)
from ai_film_studio.storyboard.domain.json_codec import decode_json
from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage
from ai_film_studio.storyboard.infrastructure.stage_repository import (
    Document,
    StageEvidence,
    StageRepository,
    verify_stage_identity,
)

_LOG = logging.getLogger(__name__)


class GenerationCache:
    """Reuse only complete, compatible stage evidence for the requested intent."""

    def __init__(self, storage: ProjectStorage, stages: StageRepository) -> None:
        self._storage = storage
        self._stages = stages

    def lookup(
        self, identity: GenerationIdentity, model_type: type[Document], *, enabled: bool = True
    ) -> StageEvidence[Document] | None:
        """Return independently validated evidence, or a cold or invalid cache miss."""
        if not enabled:
            return None
        key = identity.generation_key()
        raw: bytes | None = None
        try:
            raw = self._storage.read_bytes(f".storyboard/cache/{key}.json")
            index = CacheIndex.model_validate(decode_json(raw))
            if index.generation_key_sha256 != key:
                raise PersistenceError("Cache index generation key differs from its filename.")
            parts = index.artifact_reference.split("/")
            if (
                len(parts) != 5
                or parts[:2] != [".storyboard", "stages"]
                or parts[-1] != "stage-artifact.json"
            ):
                raise PersistenceError("Cache index does not reference a scoped stage manifest.")
            accepted = AcceptedStage(
                source_execution_id=parts[2],
                stage_id=parts[3],
                artifact_reference=index.artifact_reference,
                generation_key_sha256=key,
                content_sha256=index.artifact_content_sha256,
            )
            evidence = self._stages.read_evidence(accepted, identity.stage_kind, model_type)
            verify_stage_identity(identity, evidence)
            request_digest = evidence.attempt.request_identity_sha256 if evidence.attempt else None
            if (
                index.provenance_reference != evidence.artifact.provenance_reference
                or index.accepted_request_sha256 != request_digest
            ):
                raise PersistenceError("Cache index does not match provenance or accepted request.")
            return evidence
        except FileNotFoundError:
            return None
        except (CreativeValidationError, PersistenceError, ValidationError) as exc:
            _LOG.warning(
                "storyboard_cache_miss", extra={"generation_key": key, "reason": type(exc).__name__}
            )
            if raw is not None:
                self._quarantine(key, raw)
            return None

    def store(
        self, identity: GenerationIdentity, accepted: AcceptedStage, model_type: type[Document]
    ) -> CacheIndex:
        """Publish a cache pointer after its accepted content and metadata verify."""
        evidence = self._stages.read_evidence(accepted, identity.stage_kind, model_type)
        verify_stage_identity(identity, evidence)
        now = datetime.now(UTC)
        index = CacheIndex(
            schema_version="1.0",
            generation_key_sha256=identity.generation_key(),
            artifact_reference=accepted.artifact_reference,
            artifact_content_sha256=accepted.content_sha256,
            provenance_reference=evidence.artifact.provenance_reference,
            accepted_request_sha256=(
                evidence.attempt.request_identity_sha256 if evidence.attempt else None
            ),
            created_at=now,
            updated_at=now,
        )
        self._storage.replace_json(f".storyboard/cache/{index.generation_key_sha256}.json", index)
        return index

    def _quarantine(self, key: str, raw: bytes) -> None:
        digest = sha256(raw).hexdigest()
        try:
            self._storage.publish_bytes(f".storyboard/quarantine/cache-{key}-{digest}.json", raw)
        except ProtectedOutputError:
            return
        except PersistenceError:
            _LOG.warning("storyboard_cache_quarantine_failed", extra={"generation_key": key})
