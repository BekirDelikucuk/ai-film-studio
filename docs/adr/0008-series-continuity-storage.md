# ADR 0008 — Series continuity storage

**Status** Accepted on 2026-12-04.

Store series continuity in a project-local SQLite database accessed through Python's standard library. The first increment needs ordered episode reads, traceable corrections and atomic updates to a series and its history. Each committed revision is immutable. A transaction checks the expected revision and advances the current series revision after saving the new one.

Character registry records and creative approvals remain in their existing stores. Continuity pins and verifies those records through their existing readers. The database stores editorial facts, plot threads and references to the supporting evidence.

The Typer CLI provides local editing and review. The application, storage and CLI stay in the existing modular monolith. The feature adds no third-party dependency.
