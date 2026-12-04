"""Transactional SQLite storage for immutable continuity snapshots."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager

from ai_film_studio.continuity.models import Series
from ai_film_studio.storyboard.application.content_identity import canonical_json
from ai_film_studio.storyboard.domain.json_codec import MAX_DOCUMENT_BYTES
from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage
from ai_film_studio.storyboard.infrastructure.resource_coordination import _mkdir

_SCHEMA_VERSION = 1
_DATABASE = ".continuity/series.sqlite3"


class ContinuityConflict(ValueError):
    """The requested edit conflicts with the current revision."""


class ContinuityStore:
    def __init__(self, project: ProjectStorage) -> None:
        self.project = project

    @contextmanager
    def connect(self, *, write: bool = False) -> Iterator[sqlite3.Connection | None]:
        path = self.project.resolve(_DATABASE)
        if not write and not path.exists():
            yield None
            return
        for suffix in ("", "-journal", "-wal", "-shm"):
            candidate = self.project.resolve(_DATABASE + suffix)
            if candidate.exists() and (not candidate.is_file() or candidate.stat().st_nlink != 1):
                raise ValueError("Continuity storage requires an ordinary local database file.")
        if write:
            _mkdir(path.parent)
        mode = "rwc" if write else "ro"
        with closing(sqlite3.connect(f"{path.as_uri()}?mode={mode}", uri=True)) as connection:
            connection.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, MAX_DOCUMENT_BYTES * 2)
            connection.execute("PRAGMA trusted_schema = OFF")
            connection.execute("PRAGMA foreign_keys = ON")
            with connection:
                connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                version = connection.execute("PRAGMA user_version").fetchone()[0]
                if version == 0:
                    if connection.execute("SELECT 1 FROM sqlite_schema LIMIT 1").fetchone():
                        raise ValueError("Unsupported continuity database schema.")
                    if not write:
                        yield None
                        return
                    connection.execute(
                        "CREATE TABLE revisions (series_id TEXT NOT NULL, digest TEXT NOT NULL, "
                        "payload BLOB NOT NULL, PRIMARY KEY (series_id, digest))"
                    )
                    connection.execute(
                        "CREATE TABLE heads (series_id TEXT PRIMARY KEY NOT NULL, "
                        "digest TEXT NOT NULL, FOREIGN KEY (series_id, digest) "
                        "REFERENCES revisions (series_id, digest))"
                    )
                    connection.execute(f"PRAGMA user_version = {_SCHEMA_VERSION}")
                elif version != _SCHEMA_VERSION:
                    raise ValueError("Unsupported continuity database schema.")
                yield connection

    @staticmethod
    def head(connection: sqlite3.Connection, series_id: str) -> str | None:
        row = connection.execute(
            "SELECT digest FROM heads WHERE series_id = ?", (series_id,)
        ).fetchone()
        return str(row[0]) if row else None

    @staticmethod
    def read(connection: sqlite3.Connection, series_id: str, digest: str) -> Series:
        row = connection.execute(
            "SELECT payload FROM revisions WHERE series_id = ? AND digest = ?",
            (series_id, digest),
        ).fetchone()
        if row is None:
            raise ValueError("Continuity revision was not found for this series.")
        payload = row[0]
        if not isinstance(payload, bytes) or len(payload) > MAX_DOCUMENT_BYTES:
            raise ValueError("Continuity revision exceeds the document limit or is invalid.")
        series = Series.model_validate_json(payload)
        if series.series_id != series_id or series.identity() != digest:
            raise ValueError("Continuity revision digest or identity mismatch.")
        return series

    def publish(
        self, connection: sqlite3.Connection, expected_head: str | None, series: Series
    ) -> None:
        if self.head(connection, series.series_id) != expected_head:
            raise ContinuityConflict("The series changed since this revision was opened.")
        payload = canonical_json(series)
        if len(payload) > MAX_DOCUMENT_BYTES:
            raise ValueError("Continuity revision exceeds the document limit.")
        digest = series.identity()
        connection.execute(
            "INSERT INTO revisions VALUES (?, ?, ?)", (series.series_id, digest, payload)
        )
        connection.execute(
            "INSERT INTO heads VALUES (?, ?) ON CONFLICT(series_id) "
            "DO UPDATE SET digest = excluded.digest",
            (series.series_id, digest),
        )
