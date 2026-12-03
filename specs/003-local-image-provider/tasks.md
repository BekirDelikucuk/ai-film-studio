# Tasks: Local Image Provider

**Status:** Feature 003 was approved for local release. Tasks T001 through T014 and T016 are verified. T015 passed live six-shot acceptance. The developer deferred the disconnected criterion, which remains unverified. The local annotated release tag records T017. See [acceptance.md](acceptance.md).

## 788 — Foundation and single-shot generation
- [x] T001 Review remaining source and tests (shot_plan.py, validation.py, json_codec.py, storyboard config/bootstrap/CLI and resource tests); record approved design and branch from baseline. No dependency changes.
- [x] T002 [US1] Write strict contract and identity tests in `tests/unit/image_provider/test_models.py`; implement `domain/models.py`, `domain/errors.py`, and `config.py` (FR-003/004/014/015).
- [x] T003 [US1] Test verified revision/approval and reference binding rejection in `tests/unit/image_provider/test_creative_input.py`; implement `application/ports.py` and `infrastructure/creative_input.py` (FR-001/003).
- [x] T004 [US1] Test pure prompt/workflow construction and exact node/API constraints in `tests/unit/image_provider/test_workflow.py`; implement `application/requests.py`, `application/workflow.py` (FR-002/006).
- [x] T005 [US1] Test storage path attacks, atomic publication and corruption in `tests/unit/image_provider/test_storage.py`; implement `infrastructure/storage.py` (FR-009/010/015).
- [x] T006 [US1] Test loopback transport, malformed/oversize responses, deadlines, no duplicate POST, history/metadata and output validation in `tests/unit/image_provider/test_comfyui.py`; implement `infrastructure/comfyui.py` (FR-004/005/008/009).
- [x] T007 [US1] Test admission/ownership, process crash gaps, cleanup failure, reciprocal resource exclusion in `tests/unit/image_provider/test_resources.py` and `tests/unit/storyboard/test_model_session.py`; implement `infrastructure/resources.py`, `infrastructure/runtime.py` and minimal existing Ollama admission guard (FR-007/008).
- [x] T008 [US1] Test fake single-shot orchestration and failure publication in `tests/unit/image_provider/test_service.py`; implement `application/service.py`, `bootstrap.py` (FR-001–010/014).

## 789 — Sequential batch, review and integration
- [x] T009 [US2] Test checkpoint crash reconciliation, verified reuse, no duplicate uncertain dispatch and targeted regeneration in `tests/unit/image_provider/test_batch.py`; extend `application/service.py`, `infrastructure/storage.py` (FR-010/011).
- [x] T010 [US2] Test recovery including operator confirmation, prior evidence archive, unknown PID refusal and reciprocal guard in `tests/unit/image_provider/test_recovery.py`; extend `infrastructure/resources.py`, `infrastructure/runtime.py` (FR-007/008/011).
- [x] T011 [US3] Test approval hash binding, multiple candidates, explicit selection, incomplete export and original timing preservation in `tests/unit/image_provider/test_review.py`; implement `application/review.py`, extend storage (FR-012).
- [x] T012 [US3] Test lazy CLI, exit codes, safe arguments and no inference for inspect/approve/export in `tests/unit/image_provider/test_cli.py`; implement `interfaces/cli.py`, extend root `interfaces/cli.py` (FR-013).
- [x] T013 [US1][US2][US3] Integration tests in `tests/integration/test_image_provider_integration.py` using verified fixture revisions, fake HTTP transport/runtime, six-shot resume and approved export; verify renderer compatibility without changing its contract (SC-002/003/006).

## 790 — Acceptance and release
- [x] T014 Review schemas/implementation parity, fault injection, security and all traceability obligations; record targeted tests and lint/format/strict type checks.
- [ ] T015 Explicitly authorized real hardware acceptance: verify pinned runtime/model profile, generate six pilot candidates sequentially, report resources/time, verify cleanup; disconnected one-shot test; record actual technical and visual status separately (SC-001/004).
- [x] T016 Full regression, Ruff lint and canonical LF format, strict Mypy configured scope; record counts and known limitations; update README, quickstart, acceptance and traceability records (SC-005).
- [ ] T017 Obtain developer release approval, commit verified feature and approved ADR/specs; integrate and annotate proposed `v0.3.0-local-image-provider` only with explicit release authorization. Preserve prior tags and untracked handoff.

## Dependencies & execution order
T001 → T002 → T003/T004/T005 → T006/T007 → T008 → T009/T010/T011 → T012 → T013 → T014 → T015 → T016 → T017. No parallel GPU inference. Test files may be grouped for terminal execution but each task has independent evidence. Release is blocked on technical acceptance, not by pretending rejected images are approved. Final human-approved pilot remains Feature 005 deliverable.
