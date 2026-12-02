# JSON Schema Contracts

**Feature:** 002-storyboard-engine
**Version:** 1.0.0
**Status:** Proposed; design approval pending
**Dialect:** JSON Schema Draft 2020-12

## 1. Scope

These contracts define structural validation for the
creative document models described in data-model.md.

The common schema contains shared definitions.

The remaining seven schema files represent document
or generation-stage structures.

Operational metadata schemas will be finalized with
provider, persistence and execution contracts.

## 2. Local Reference Resolution

Schema identifiers use a reserved .invalid domain.

These identifiers are logical resource identities,
not remote download locations.

All schema references must be resolved from
the bundled local contract registry.

Validation must not initiate network retrieval.

## 3. Runtime Validation Requirements

JSON Schema does not replace strict runtime parsing.

The runtime must independently reject:

- Duplicate JSON object keys.
- Invalid UTF-8 and non-finite numeric values.
- Boolean or float values in strict integer fields.
- Invalid or unsupported control characters.
- Identifiers outside the runtime grammar.
- Invalid schema versions.
- Incorrect frame totals and minimum shot capacity.
- Duplicate domain identifiers.
- Invalid cross-document references.
- Invalid scene and shot ordering.
- Inconsistent speaker visibility relationships.
- Speech placement and capacity violations.
- Duplicate normalized visual prompts.
- Incompatible source content hashes.
- Invalid or stale approval identities.
- Non-UTC approval timestamps.

JSON Schema defaults are annotations.

The runtime must materialize documented defaults
before canonical content hashing.

Text normalization, trimming and length checks
follow the domain data model contract.

## 4. Provider Output Boundaries

Persisted domain contracts are not automatically
the exact schemas submitted to Ollama.

Provider-specific generation schemas must remain
small and bounded.

The provider must not generate authoritative
episode identities, frame allocations or approval
records.

The visual enrichment group wrapper is an
application stage envelope.

Its schema_version is application-owned.

Provider response mapping and schema expansion
require the detailed provider contract.

## 5. Additional Runtime Invariants

Every accepted creative storyboard must agree
with the associated brief, outline, screenplay
and authoritative shot plan.

Every screenplay speech item must appear exactly
once in the assembled shot speech collections.

Dialogue order and content must remain preserved.

An approval record must identify the exact
validated creative revision and content hash.

These relationships cannot be established by
validating isolated document shapes alone.

## 6. Verification Status

Schema creation verifies JSON serialization,
unique schema IDs, local reference targets and
selected structural invariants.

It does not constitute complete meta-schema
validation or runtime acceptance.

Full schema conformance tests, positive and
negative fixtures and runtime equivalence tests
remain required.

No additional JSON Schema validation dependency
is introduced by document preparation.

## 7. Governance

Specification approval: Granted.

JSON Schema design approval: Pending.

Operational metadata contracts: Pending.

Production implementation authorization:
Not granted.

Commercial model authorization: Pending.
