"""Tests for protected atomic publication of verified media."""

import os
from pathlib import Path
from threading import Event
from unittest.mock import Mock

import pytest

from ai_film_studio.domain.errors import (
    OutputExistsError,
    ProcessCancelledError,
    RenderError,
    UnsafePathError,
)
from ai_film_studio.infrastructure.atomic_output_publisher import (
    AtomicOutputPublisher,
)

OLD_MEDIA = b"previous-verified-media"
NEW_MEDIA = b"new-verified-media"


@pytest.fixture
def publisher():
    return AtomicOutputPublisher()


@pytest.fixture
def media(tmp_path):

    root = tmp_path.resolve()

    source = root / "staged.mp4"
    target = root / "final.mp4"

    source.write_bytes(NEW_MEDIA)

    return source, target


@pytest.mark.parametrize("overwrite", [False, True])
def test_prepare_absent_output(publisher, media, overwrite):

    source, target = media

    assert (
        publisher.prepare(
            target,
            overwrite=overwrite,
        )
        == target
    )

    assert not target.exists()
    assert source.read_bytes() == NEW_MEDIA


def test_prepare_existing_output_rejected(publisher, media):

    _, target = media

    target.write_bytes(OLD_MEDIA)

    with pytest.raises(OutputExistsError):
        publisher.prepare(target)

    assert target.read_bytes() == OLD_MEDIA


def test_prepare_authorized_output(publisher, media):

    _, target = media

    target.write_bytes(OLD_MEDIA)

    assert (
        publisher.prepare(
            target,
            overwrite=True,
        )
        == target
    )

    assert target.read_bytes() == OLD_MEDIA


@pytest.mark.parametrize("overwrite", [False, True])
def test_publish_absent_output(publisher, media, overwrite):

    source, target = media

    result = publisher.publish(
        source,
        target,
        overwrite=overwrite,
    )

    assert result == target
    assert target.read_bytes() == NEW_MEDIA
    assert os.path.samefile(source, target)

    source.unlink()

    assert target.read_bytes() == NEW_MEDIA


def test_unauthorized_overwrite(publisher, media):

    source, target = media

    target.write_bytes(OLD_MEDIA)

    with pytest.raises(OutputExistsError):
        publisher.publish(source, target)

    assert target.read_bytes() == OLD_MEDIA
    assert source.read_bytes() == NEW_MEDIA


def test_authorized_replacement(publisher, media):

    source, target = media

    target.write_bytes(OLD_MEDIA)

    result = publisher.publish(
        source,
        target,
        overwrite=True,
    )

    assert result == target
    assert target.read_bytes() == NEW_MEDIA
    assert not source.exists()


def test_replacement_preserves_old_hard_link(publisher, media):

    source, target = media

    target.write_bytes(OLD_MEDIA)

    alias = target.parent / "previous.mp4"

    os.link(target, alias)

    publisher.publish(
        source,
        target,
        overwrite=True,
    )

    assert target.read_bytes() == NEW_MEDIA
    assert alias.read_bytes() == OLD_MEDIA
    assert not os.path.samefile(alias, target)


def test_identical_path_rejected(publisher, media):

    source, _ = media

    with pytest.raises(UnsafePathError):
        publisher.publish(
            source,
            source,
            overwrite=True,
        )

    assert source.read_bytes() == NEW_MEDIA


def test_hard_link_alias_rejected(publisher, media):

    source, target = media

    os.link(source, target)

    with pytest.raises(UnsafePathError):
        publisher.publish(
            source,
            target,
            overwrite=True,
        )

    assert source.read_bytes() == NEW_MEDIA
    assert target.read_bytes() == NEW_MEDIA


@pytest.mark.parametrize(
    "overwrite",
    [None, 0, 1, "yes", "false", [], {}],
)
def test_invalid_overwrite_authorization(publisher, media, overwrite):

    source, target = media

    target.write_bytes(OLD_MEDIA)

    with pytest.raises(UnsafePathError):
        publisher.prepare(
            target,
            overwrite=overwrite,
        )

    with pytest.raises(UnsafePathError):
        publisher.publish(
            source,
            target,
            overwrite=overwrite,
        )

    assert target.read_bytes() == OLD_MEDIA
    assert source.read_bytes() == NEW_MEDIA


@pytest.mark.parametrize(
    "kind",
    [
        "relative",
        "missing-parent",
        "file-parent",
        "wrong-extension",
        "directory-target",
        "traversal",
        "reserved-name",
        "non-path",
    ],
)
def test_invalid_destination(publisher, media, kind):

    source, target = media

    root = target.parent

    if kind == "relative":
        invalid = Path("relative.mp4")

    elif kind == "missing-parent":
        invalid = root / "missing" / "final.mp4"

    elif kind == "file-parent":
        parent = root / "regular-file"
        parent.write_bytes(b"file")
        invalid = parent / "final.mp4"

    elif kind == "wrong-extension":
        invalid = root / "wrong.wav"

    elif kind == "directory-target":
        invalid = root / "directory.mp4"
        invalid.mkdir()

    elif kind == "traversal":
        invalid = root / ".." / "outside.mp4"

    elif kind == "reserved-name":
        invalid = root / "CON.mp4"

    else:
        invalid = str(target)

    with pytest.raises(UnsafePathError):
        publisher.prepare(
            invalid,
            overwrite=True,
        )

    with pytest.raises(UnsafePathError):
        publisher.publish(
            source,
            invalid,
            overwrite=True,
        )

    assert source.read_bytes() == NEW_MEDIA
    assert not target.exists()


@pytest.mark.parametrize(
    "kind",
    [
        "missing",
        "relative",
        "directory",
        "wrong-extension",
        "traversal",
    ],
)
def test_invalid_source(publisher, media, kind):

    source, target = media

    target.write_bytes(OLD_MEDIA)

    root = target.parent

    if kind == "missing":
        invalid = root / "missing.mp4"

    elif kind == "relative":
        invalid = Path("relative.mp4")

    elif kind == "directory":
        invalid = root / "directory.mp4"
        invalid.mkdir()

    elif kind == "wrong-extension":
        invalid = root / "source.wav"
        invalid.write_bytes(NEW_MEDIA)

    else:
        invalid = root / ".." / "outside.mp4"

    with pytest.raises(UnsafePathError):
        publisher.publish(
            invalid,
            target,
            overwrite=True,
        )

    assert target.read_bytes() == OLD_MEDIA
    assert source.read_bytes() == NEW_MEDIA


def test_empty_source_rejected(publisher, media):

    source, target = media

    source.write_bytes(b"")
    target.write_bytes(OLD_MEDIA)

    with pytest.raises(RenderError):
        publisher.publish(
            source,
            target,
            overwrite=True,
        )

    assert target.read_bytes() == OLD_MEDIA
    assert source.read_bytes() == b""


def test_uppercase_extension(publisher, media):

    source, target = media

    output = target.with_suffix(".MP4")

    result = publisher.publish(
        source,
        output,
    )

    assert result == output
    assert output.read_bytes() == NEW_MEDIA


def test_filename_with_spaces(publisher, media):

    source, target = media

    output = target.parent / "Final Film 01.mp4"

    publisher.publish(source, output)

    assert output.read_bytes() == NEW_MEDIA


def test_unicode_filename(publisher, media):

    source, target = media

    output = target.parent / "Film-\u0131\u015f\u0131k.mp4"

    publisher.publish(source, output)

    assert output.read_bytes() == NEW_MEDIA


def test_prepare_cancelled(publisher, media):

    _, target = media

    event = Event()
    event.set()

    with pytest.raises(ProcessCancelledError):
        publisher.prepare(
            target,
            cancel_event=event,
        )

    assert not target.exists()


@pytest.mark.parametrize("existing", [False, True])
def test_publish_pre_cancelled(publisher, media, existing):

    source, target = media

    if existing:
        target.write_bytes(OLD_MEDIA)

    event = Event()
    event.set()

    with pytest.raises(ProcessCancelledError):
        publisher.publish(
            source,
            target,
            overwrite=True,
            cancel_event=event,
        )

    assert source.read_bytes() == NEW_MEDIA

    if existing:
        assert target.read_bytes() == OLD_MEDIA
    else:
        assert not target.exists()


def test_cancel_immediately_before_commit(publisher, media, monkeypatch):

    source, target = media

    target.write_bytes(OLD_MEDIA)

    event = Event()

    original = publisher._validate_path

    calls = []

    def validate(path, *, must_exist):

        result = original(
            path,
            must_exist=must_exist,
        )

        calls.append(path)

        if len(calls) == 4:
            event.set()

        return result

    monkeypatch.setattr(
        publisher,
        "_validate_path",
        validate,
    )

    with pytest.raises(ProcessCancelledError):
        publisher.publish(
            source,
            target,
            overwrite=True,
            cancel_event=event,
        )

    assert target.read_bytes() == OLD_MEDIA
    assert source.read_bytes() == NEW_MEDIA


def test_cancel_after_commit_is_not_rollback(publisher, media, monkeypatch):

    source, target = media

    event = Event()

    original_link = os.link

    def link(src, dst):

        original_link(src, dst)

        event.set()

    monkeypatch.setattr(os, "link", link)

    result = publisher.publish(
        source,
        target,
        cancel_event=event,
    )

    assert result == target
    assert event.is_set()
    assert target.read_bytes() == NEW_MEDIA


@pytest.mark.parametrize("overwrite", [False, True])
def test_late_destination_collision(publisher, media, monkeypatch, overwrite):

    source, target = media

    original_link = os.link

    def collide(src, dst):

        Path(dst).write_bytes(OLD_MEDIA)

        original_link(src, dst)

    monkeypatch.setattr(os, "link", collide)

    with pytest.raises(OutputExistsError):
        publisher.publish(
            source,
            target,
            overwrite=overwrite,
        )

    assert target.read_bytes() == OLD_MEDIA
    assert source.read_bytes() == NEW_MEDIA


def test_hard_link_failure(publisher, media, monkeypatch):

    source, target = media

    monkeypatch.setattr(
        os,
        "link",
        Mock(side_effect=OSError("Hard links unavailable.")),
    )

    with pytest.raises(RenderError):
        publisher.publish(source, target)

    assert not target.exists()
    assert source.read_bytes() == NEW_MEDIA


def test_atomic_replacement_failure(publisher, media, monkeypatch):

    source, target = media

    target.write_bytes(OLD_MEDIA)

    monkeypatch.setattr(
        os,
        "replace",
        Mock(side_effect=PermissionError("Destination is locked.")),
    )

    with pytest.raises(RenderError):
        publisher.publish(
            source,
            target,
            overwrite=True,
        )

    assert target.read_bytes() == OLD_MEDIA
    assert source.read_bytes() == NEW_MEDIA


def test_absent_target_never_uses_replace(publisher, media, monkeypatch):

    source, target = media

    replace = Mock(side_effect=AssertionError("Unexpected replacement."))

    monkeypatch.setattr(
        os,
        "replace",
        replace,
    )

    publisher.publish(
        source,
        target,
        overwrite=True,
    )

    replace.assert_not_called()

    assert target.read_bytes() == NEW_MEDIA


def test_existing_target_uses_replace_only(publisher, media, monkeypatch):

    source, target = media

    target.write_bytes(OLD_MEDIA)

    link = Mock(side_effect=AssertionError("Unexpected hard-link creation."))

    monkeypatch.setattr(os, "link", link)

    publisher.publish(
        source,
        target,
        overwrite=True,
    )

    link.assert_not_called()

    assert target.read_bytes() == NEW_MEDIA
    assert not source.exists()


def test_no_unsafe_fallback_after_replace_failure(publisher, media, monkeypatch):

    source, target = media

    target.write_bytes(OLD_MEDIA)

    replace = Mock(side_effect=OSError("Atomic replacement failed."))

    link = Mock()

    monkeypatch.setattr(
        os,
        "replace",
        replace,
    )

    monkeypatch.setattr(os, "link", link)

    with pytest.raises(RenderError):
        publisher.publish(
            source,
            target,
            overwrite=True,
        )

    replace.assert_called_once()
    link.assert_not_called()

    assert target.read_bytes() == OLD_MEDIA
    assert source.read_bytes() == NEW_MEDIA
