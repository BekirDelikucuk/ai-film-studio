# T047-C01 Visual Stage Envelope Compatibility

Version 1.0.0. Authorized by the T047 blocker-resolution instruction.

The visual mapper historically wrote a results-only stage envelope. The
approved persisted schema requires schema_version 1.0. A real archived
visual-shot-001 artifact passes the legacy runtime and fails that schema.
Adding the version makes the original runtime reject an extra field.

Keep the provider proposal schema and prompt unchanged. Validate legacy
results-only stages against a separate strict legacy contract. Write new
visual groups with schema_version 1.0. Use the visual stage algorithm
identity 1.1 for new writes and 1.0 for archived documents. The schema
version in provider-stage provenance retains its existing 1.0 value.
Stage reads select the envelope from the recorded algorithm and verify
its canonical hash before returning the typed result. Legacy serialization
contains only results. Unknown algorithms and unsupported fields fail
validation.

New ordinary cache lookup uses the new key and leaves old indexes intact.
Explicit recovery can reuse a legacy accepted stage from the prior
execution only if the exact legacy intent, artifact, hash, attempt and
provenance validate. It carries the source reference forward under its
original key. A later recovery can follow that accepted reference again.
No artifact, provenance or cache migration is performed.

Tests exercise both strict envelopes, historical canonical identity,
recovery and cache separation, rejection of malformed data, and new
persisted output through the fake-provider pipeline. T046 identity and
approval remain independent of the visual stage envelope.

A cold generation may issue new visual requests where only legacy
cache entries exist. Existing stage evidence remains readable.
