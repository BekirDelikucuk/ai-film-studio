"""Filesystem security tests for cache identity generation."""

import hashlib
import os
import subprocess
from pathlib import Path
from threading import Event
from types import SimpleNamespace

import pytest

from ai_film_studio.domain.errors import (
    CacheError,
    ProcessCancelledError,
)
from ai_film_studio.infrastructure import cache_keys


@pytest.fixture
def source_file(tmp_path):

    path = tmp_path.resolve() / "source.bin"

    path.write_bytes(b"source-content" * 200000)

    return path


def test_symbolic_link_rejected(source_file):

    link = source_file.parent / "linked.bin"

    link.symlink_to(source_file)

    with pytest.raises(CacheError):
        cache_keys.hash_file(link)


def test_symbolic_link_parent_rejected(tmp_path):

    root = tmp_path.resolve()

    real = root / "real"
    real.mkdir()

    source = real / "source.bin"
    source.write_bytes(b"content")

    alias = root / "alias"

    alias.symlink_to(
        real,
        target_is_directory=True,
    )

    with pytest.raises(CacheError):
        cache_keys.hash_file(alias / source.name)


@pytest.mark.skipif(
    os.name != "nt",
    reason="Windows junction test",
)
def test_windows_junction_rejected(tmp_path):

    root = tmp_path.resolve()

    real = root / "real"
    real.mkdir()

    source = real / "source.bin"
    source.write_bytes(b"content")

    junction = root / "junction"

    result = subprocess.run(
        [
            "cmd.exe",
            "/c",
            "mklink",
            "/J",
            str(junction),
            str(real),
        ],
        capture_output=True,
        text=False,
        check=False,
        timeout=15,
    )

    assert result.returncode == 0, result.stderr.decode(
        "utf-8",
        errors="replace",
    )

    try:
        with pytest.raises(CacheError):
            cache_keys.hash_file(junction / source.name)

    finally:
        os.rmdir(junction)


def test_reparse_metadata_rejected():

    metadata = SimpleNamespace(
        st_mode=0o100644,
        st_file_attributes=0x400,
    )

    with pytest.raises(CacheError):
        cache_keys._reject_reparse_point(metadata)


def test_invalid_parent_directory(
    source_file,
    monkeypatch,
):

    original = Path.lstat

    def lstat(path):

        if path == source_file.parent:
            return SimpleNamespace(
                st_mode=0o100644,
                st_file_attributes=0,
            )

        return original(path)

    monkeypatch.setattr(
        Path,
        "lstat",
        lstat,
    )

    with pytest.raises(CacheError):
        cache_keys.hash_file(source_file)


def test_file_open_failure(
    source_file,
    monkeypatch,
):

    original = Path.open

    def open_file(path, *args, **kwargs):

        if path == source_file:
            raise PermissionError("Access denied.")

        return original(
            path,
            *args,
            **kwargs,
        )

    monkeypatch.setattr(
        Path,
        "open",
        open_file,
    )

    with pytest.raises(CacheError):
        cache_keys.hash_file(source_file)


def changed_metadata(metadata):

    return SimpleNamespace(
        st_dev=metadata.st_dev,
        st_ino=metadata.st_ino,
        st_size=metadata.st_size,
        st_mtime_ns=metadata.st_mtime_ns + 1,
        st_ctime_ns=metadata.st_ctime_ns,
    )


def test_changed_before_hashing(
    source_file,
    monkeypatch,
):

    original = os.fstat

    def fstat(fd):

        return changed_metadata(original(fd))

    monkeypatch.setattr(
        cache_keys.os,
        "fstat",
        fstat,
    )

    with pytest.raises(
        CacheError,
        match="changed before hashing",
    ):
        cache_keys.hash_file(source_file)


def test_changed_during_hashing(
    source_file,
    monkeypatch,
):

    original = os.fstat

    calls = 0

    def fstat(fd):

        nonlocal calls

        calls += 1

        result = original(fd)

        if calls == 2:
            return changed_metadata(result)

        return result

    monkeypatch.setattr(
        cache_keys.os,
        "fstat",
        fstat,
    )

    with pytest.raises(
        CacheError,
        match="changed during hashing",
    ):
        cache_keys.hash_file(source_file)


def test_changed_after_hashing(
    source_file,
    monkeypatch,
):

    original = cache_keys._validate_local_file

    calls = 0

    def validate(path):

        nonlocal calls

        calls += 1

        result = original(path)

        if calls == 2:
            return changed_metadata(result)

        return result

    monkeypatch.setattr(
        cache_keys,
        "_validate_local_file",
        validate,
    )

    with pytest.raises(
        CacheError,
        match="changed after hashing",
    ):
        cache_keys.hash_file(source_file)


class ReadHook:
    def __init__(self, stream, hook):

        self.stream = stream
        self.hook = hook
        self.triggered = False

    def __enter__(self):

        self.stream.__enter__()

        return self

    def __exit__(self, *args):

        return self.stream.__exit__(*args)

    def fileno(self):

        return self.stream.fileno()

    def read(self, size):

        data = self.stream.read(size)

        if data and not self.triggered:
            self.triggered = True

            self.hook()

        return data


def install_read_hook(
    monkeypatch,
    path,
    hook,
):

    original = Path.open

    def open_file(candidate, *args, **kwargs):

        stream = original(
            candidate,
            *args,
            **kwargs,
        )

        if candidate == path and args and args[0] == "rb":
            return ReadHook(
                stream,
                hook,
            )

        return stream

    monkeypatch.setattr(
        Path,
        "open",
        open_file,
    )


def test_cancel_during_streaming(
    source_file,
    monkeypatch,
):

    event = Event()

    install_read_hook(
        monkeypatch,
        source_file,
        event.set,
    )

    with pytest.raises(ProcessCancelledError):
        cache_keys.hash_file(
            source_file,
            cancel_event=event,
        )


def test_file_growth_during_hashing(
    source_file,
    monkeypatch,
):

    def grow():

        with source_file.open("ab") as stream:
            stream.write(b"new-content" * 100000)

    install_read_hook(
        monkeypatch,
        source_file,
        grow,
    )

    with pytest.raises(CacheError):
        cache_keys.hash_file(source_file)


def test_file_truncation_during_hashing(
    source_file,
    monkeypatch,
):

    def truncate():

        with source_file.open("r+b") as stream:
            stream.truncate(10)

    install_read_hook(
        monkeypatch,
        source_file,
        truncate,
    )

    with pytest.raises(CacheError):
        cache_keys.hash_file(source_file)


def test_read_failure_during_hashing(
    source_file,
    monkeypatch,
):

    def fail():

        raise OSError("Synthetic read failure.")

    install_read_hook(
        monkeypatch,
        source_file,
        fail,
    )

    with pytest.raises(CacheError):
        cache_keys.hash_file(source_file)


def test_hash_does_not_modify_source(source_file):

    before = source_file.read_bytes()

    result = cache_keys.hash_file(source_file)

    assert result == hashlib.sha256(before).hexdigest()

    assert source_file.read_bytes() == before


def test_hash_chunk_size_is_bounded(
    source_file,
    monkeypatch,
):

    original = Path.open

    read_sizes = []

    class TrackingStream(ReadHook):
        def read(self, size):

            read_sizes.append(size)

            return self.stream.read(size)

    def open_file(candidate, *args, **kwargs):

        stream = original(
            candidate,
            *args,
            **kwargs,
        )

        if candidate == source_file:
            return TrackingStream(
                stream,
                lambda: None,
            )

        return stream

    monkeypatch.setattr(
        Path,
        "open",
        open_file,
    )

    cache_keys.hash_file(source_file)

    assert len(read_sizes) > 2

    assert all(0 < size <= 1024 * 1024 for size in read_sizes)
