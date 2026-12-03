# Feature 006: Character and Location Management

**Status:** Developer approved. See [approval.md](approval.md).

**Baseline:** `72679efb924522b9febad96ad73f4ca68c5133ef`

## Objective

Reuse recurring characters and locations across episodes while preserving the exact identities, reference permissions, and voice choices used by earlier approved work. Validate the integration against a second disposable episode fixture. The published pilot remains immutable.

## Proposed requirements

| ID | Requirement |
|---|---|
| FR-001 | Maintain project-local character and location profiles with stable registry IDs and immutable, identifiable revisions. Reuse these independently of episode-local identifiers. |
| FR-002 | Retain existing character appearance, wardrobe, personality and motivation fields and existing location description, details, lighting and atmosphere fields. Retain source lineage when importing from an approved creative revision. |
| FR-003 | Record exact approved character reference bytes, reference scope and source approval identity. Verify bytes when importing and when projecting references for a new episode. An image selected for the pilot does not confer a character-reference approval. |
| FR-004 | Record explicit Kokoro voice selections bound to the intended character and runtime voice identity. Reusing or changing a voice for another episode requires the approved scope. A WAV clip approval alone carries no reusable casting permission. |
| FR-005 | Require an explicit map from each episode-local character or location ID to a registry revision. Generate a stable snapshot of selected profiles and compatible downstream reference and voice inputs. Preserve all existing creative revision and provider approval rules. |
| FR-006 | Provide local creation, inspection, revision and snapshot preparation commands. Validate paths and exact content digests and publish atomically. Refuse ambiguous selection, stale references and accidental overwrites. |

## Proposed scope decisions

- Start with a project-local file registry and explicit snapshots. Existing episode-local schemas, approved revisions and output contracts stay compatible.
- Import appearance and location descriptions from the verified pilot. Preserve any imported face reference's precise scope. Initial Emma reference or casting reuse will require approval tied to the reusable profile.
- Treat the registry as a selection and export boundary. Automatically rewriting prompts and approved creative revisions, voice cloning, advanced story continuity, UI and media generation are outside this feature.

## Acceptance

- A second episode fixture selects and reuses a character revision, approved reference, voice profile and location. Its generated inputs satisfy existing provider contracts.
- A newer registry revision leaves previously captured episode snapshots valid and unchanged. Stable registry IDs distinguish records even when display names match.
- Tampered bytes, incompatible voice identity, missing or insufficient reference scope, deleted selections, and unsafe paths fail closed.
- The existing pilot MP4 and approved creative, image, and speech artifacts retain their validated digests. Ordinary tests use local fixtures and require no inference.
