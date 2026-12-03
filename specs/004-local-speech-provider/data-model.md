# Speech provider contracts v1.0

All persisted documents use bounded UTF-8 JSON, strict validation and canonical structured digests. Clip byte hashes use raw SHA-256. Paths are project-relative and checked by storage on every use.

| Record | Required identity and payload |
|---|---|
| Voice assignment | Explicit narrator voice when narration exists and voice IDs indexed by character ID. Voice IDs resolve against verified runtime assets. |
| Speech request | Revision ID, creative content digest, approval ID, shot ID, speech ID, source, kind, nullable speaker, exact text, assigned voice, shot frame count and runtime profile digest. Request identity is the canonical digest of this record. |
| Runtime profile | Runtime and package inventory digest, model/config hashes, voice ID/file hash mappings and English pipeline identity. CPU, 24 kHz, mono PCM16 and synthesis speed 1.0 are fixed in the first profile. |
| Clip | Request identity, relative WAV path, raw digest, byte length and exact sample count. Codec and format must be verified from file bytes. Attempt provenance records actual runtime and timing. |
| Checkpoint | Job ID, ordered requests, persisted operation identities and clip references. Reconcile published clips before dispatch. A malformed checkpoint fails closed. |
| Manifest | Revision and approval identity, source-ordered shots and clips, original shot frames, total speech samples and fit result for each shot. Include silent shots with zero clips. A speech-only exact fit is `samples <= frames * 1000`. |

Proposed project storage roots are `.speech/jobs`, `.speech/clips`, `.speech/attempts` and `.speech/exports`. Add versioned fixtures as the implemented boundaries are exercised.
