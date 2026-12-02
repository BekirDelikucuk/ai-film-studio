"""Test ordered, lossless context admission for generation request groups."""

import json
from importlib import import_module

import pytest

from ai_film_studio.storyboard.application.provider_ports import GenerationOptions
from ai_film_studio.storyboard.domain.enums import StageKind
from ai_film_studio.storyboard.domain.errors import ContextCapacityError


def partition(stage: StageKind, values: list[tuple[str, str, str]]):
    module = import_module("ai_film_studio.storyboard.application.request_partitioning")
    items = [
        module.PartitionItem(identity, scene, {"action": text}) for identity, scene, text in values
    ]
    return module.partition_requests(
        stage,
        items,
        {"continuity": "Preserve the red lamp."},
        GenerationOptions(
            num_ctx=4096, num_predict=512, temperature=0.2, seed=42, keep_alive_seconds=120
        ),
        character_count=0,
    )


def test_keeps_admitted_pairs_and_does_not_cross_visual_scene_boundary() -> None:
    source = [("a", "scene-1", "Open."), ("b", "scene-1", "Close."), ("c", "scene-2", "Look.")]
    groups = partition(StageKind.VISUAL_ENRICHMENT, source)
    assert [group.item_ids for group in groups] == [("a", "b"), ("c",)]
    assert groups == partition(StageKind.VISUAL_ENRICHMENT, source)


def test_splits_oversized_pair_without_omitting_essential_data() -> None:
    text = "a" * 1200
    groups = partition(
        StageKind.SCREENPLAY_GROUP, [("scene-1", "scene-1", text), ("scene-2", "scene-2", text)]
    )
    assert [group.item_ids for group in groups] == [("scene-1",), ("scene-2",)]
    for group in groups:
        source = json.loads(group.messages[1].content)
        assert source["continuity"] == "Preserve the red lamp."
        assert source["scenes"] == [{"action": text}]
        assert group.schema["properties"]["scenes"]["maxItems"] == 1


def test_split_pair_does_not_regroup_its_second_item() -> None:
    groups = partition(
        StageKind.SCREENPLAY_GROUP,
        [
            ("scene-1", "scene-1", "a" * 1550),
            ("scene-2", "scene-2", "b" * 600),
            ("scene-3", "scene-3", "Short."),
        ],
    )
    assert [group.item_ids for group in groups] == [("scene-1",), ("scene-2",), ("scene-3",)]


def test_rejects_single_item_that_cannot_fit() -> None:
    with pytest.raises(ContextCapacityError, match="shot-1"):
        partition(StageKind.VISUAL_ENRICHMENT, [("shot-1", "scene-1", "a" * 4000)])
