# Feature 006 implementation plan

**Status:** Developer approved. See [approval.md](approval.md).

Keep the local modular monolith. Add a small registry context with Pydantic records, application services for import and explicit selection, and a file storage adapter. Reuse existing revision verification, local path checks, canonical hashing and atomic publication patterns. Do not add a dependency or migrate existing project data implicitly.

- Use the Feature 002 `CharacterProfile` and `LocationProfile` fields as the compatibility basis. Track a stable registry ID and an immutable revision ID separately from the episode ID. Link imported revisions back to their verified source.
- Store scope and evidence separately from descriptive metadata. Revalidate PNG and existing approval relationships before exposing an image reference. Validate a voice against the pinned Kokoro profile rather than relying on a display name or a rendered WAV.
- Make snapshots explicit and ordered. Map registered profiles to existing episode-local identifiers and produce provider-compatible proposed inputs. Current image, speech and creative approval boundaries continue to apply at consumption.
- Use a project lock and exclusive publication for versioned records and snapshots. Keep generated evidence in an ignored test project. No provider process is needed for the registry's ordinary operations.
- Propose a lazy registry CLI for create, inspect, revise and snapshot operations. Finalize names and persistence schemas after approval and baseline verification.

The Feature 005 release is the starting baseline. The pilot's registered source remains the approved creative revision and existing asset records. Test reuse in a separate fixture before any optional pilot metadata import.
