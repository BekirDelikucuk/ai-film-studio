from hashlib import sha256

import pytest
from PIL import Image

from ai_film_studio.image_provider.domain.errors import ImageProviderError
from ai_film_studio.image_provider.domain.models import ReferenceBinding
from ai_film_studio.interfaces.cli_runtime import run_cli
from ai_film_studio.registry.models import ReferenceGrant, RegistryRecord, Selection, VoiceGrant
from ai_film_studio.registry.service import prepare_snapshot
from ai_film_studio.registry.storage import RegistryStore
from ai_film_studio.storyboard.application.content_identity import canonical_json
from ai_film_studio.storyboard.domain.story_outline import CharacterProfile, LocationProfile


def character(appearance="Silver coat"):
    return CharacterProfile(
        character_id="original-emma",
        name="Emma",
        appearance=appearance,
        wardrobe="",
        personality="",
        motivation="",
    )


def test_pinned_revisions_remain_reusable(tmp_path):
    store = RegistryStore(tmp_path)
    revision = store.publish(RegistryRecord(registry_id="emma", profile=character()))
    updated = store.publish(RegistryRecord(registry_id="emma", profile=character("Blue coat")))
    assert revision != updated
    key = Selection(registry_id="emma", revision_sha256=revision)
    snapshot = prepare_snapshot(store, {"new-emma": key}, {}, None)
    assert snapshot.characters["new-emma"].appearance == "Silver coat"
    assert snapshot.characters["new-emma"].character_id == "new-emma"


def test_voice_is_bound_to_runtime(tmp_path):
    store = RegistryStore(tmp_path)
    record = RegistryRecord(
        registry_id="emma",
        profile=character(),
        voice=VoiceGrant(voice_id="af_heart", runtime_sha256="a" * 64),
    )
    key = Selection(registry_id="emma", revision_sha256=store.publish(record))
    with pytest.raises(ValueError, match="voice runtime"):
        prepare_snapshot(store, {"emma": key}, {}, "b" * 64)
    result = prepare_snapshot(store, {"emma": key}, {}, "a" * 64)
    assert result.voices.characters == {"emma": "af_heart"}


def test_unavailable_or_tampered_registry_record_is_rejected(tmp_path):
    store = RegistryStore(tmp_path)
    record = RegistryRecord(registry_id="emma", profile=character())
    key = Selection(registry_id="emma", revision_sha256=store.publish(record))
    path = tmp_path / ".registry" / "emma" / f"{key.revision_sha256}.json"
    path.write_text('{"invalid":true}', encoding="utf-8")
    with pytest.raises(ValueError):
        store.read(key)


def test_snapshot_revalidates_reference_and_projects_compatible_evidence(tmp_path):
    store = RegistryStore(tmp_path)
    image = tmp_path / "reference.png"
    Image.new("RGB", (8, 8)).save(image)
    digest = sha256(image.read_bytes()).hexdigest()
    identity = {
        "character_id": "original-emma",
        "path": image.name,
        "sha256": digest,
        "approval_id": "approval-reference",
        "scope": "face only",
    }
    (tmp_path / "reference-approval.json").write_bytes(
        canonical_json(
            {
                **identity,
                "schema_version": "1.0",
                "approval_method": "explicit_user_confirmation",
            }
        )
    )
    binding = ReferenceBinding.model_validate(
        {
            **identity,
            "weight": 0.5,
            "weight_type": "linear",
            "combine_embeds": "concat",
            "embeds_scaling": "V only",
            "start_at": 0,
            "end_at": 1,
        }
    )
    record = RegistryRecord(
        registry_id="emma",
        profile=character(),
        reference=ReferenceGrant(binding=binding, approval_path="reference-approval.json"),
    )
    key = Selection(registry_id="emma", revision_sha256=store.publish(record))
    location = RegistryRecord(
        registry_id="station",
        profile=LocationProfile(
            location_id="old-station",
            name="Station",
            description="Observatory",
            visual_details="",
            lighting="",
            atmosphere="",
        ),
    )
    location_key = Selection(registry_id="station", revision_sha256=store.publish(location))
    snapshot = prepare_snapshot(store, {"new-emma": key}, {"new-station": location_key}, None)
    assert snapshot.locations["new-station"].location_id == "new-station"
    reference = snapshot.references["new-emma"]
    from ai_film_studio.image_provider.infrastructure.creative_input import LocalCreativeInput

    assert (
        LocalCreativeInput(tmp_path).read_reference(reference.binding, reference.approval_path)
        == image.read_bytes()
    )
    saved = store.publish_snapshot(snapshot)
    assert store.publish_snapshot(snapshot) == saved
    image.write_bytes(b"tampered")
    with pytest.raises(ImageProviderError, match="digest"):
        prepare_snapshot(store, {"new-emma": key}, {}, None)


def test_cli_requires_confirmation_for_reusable_grants(tmp_path):
    record = RegistryRecord(
        registry_id="emma",
        profile=character(),
        voice=VoiceGrant(voice_id="af_heart", runtime_sha256="a" * 64),
    )
    (tmp_path / "record.json").write_bytes(canonical_json(record))
    args = ["registry", "create", "record.json", "--project-root", str(tmp_path)]
    assert run_cli(args) == 1
    assert run_cli([*args, "--confirm-reuse"]) == 0
    assert run_cli(["registry", "inspect", "emma", "--project-root", str(tmp_path)]) == 0
