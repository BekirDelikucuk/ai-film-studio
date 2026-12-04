# Feature 016 technical plan

**Status** Approved on 2026-12-05.

## Template and batch inputs

A versioned template defines the local episode preparation workflow, its required evidence and the approved preparation profile. Store the validated template as immutable canonical JSON and select it by SHA-256. The first profile uses the existing single-revision episode orchestrator and its shot and duration limits. Record the existing renderer profile for downstream use.

A batch pins the template digest and an ordered list of episode inputs. Each entry names the episode ID, expected creative revision ID and its content SHA-256. Optional initial bindings identify the image export, speech job and project-relative speech approval document. Allocate a stable batch identity from the validated input and preserve it across retries. Validate distinct episode IDs and verify that each creative revision belongs to its named episode.

## Gates and preparation

Check creative approval for the exact expected revision before preparation. When approved upstream evidence becomes available, an explicit bind command records image export ID, speech job ID and the SHA-256 of the speech approval document. An identical binding is idempotent. A different input selection requires a new batch entry identity. Verify the image export's creative binding, image candidate approvals and speech evidence through the existing episode orchestrator. Missing prerequisites remain visible as waiting. Supplied evidence with a wrong identity, conflicting approval or failed verification is a recorded failure.

After the evidence gates pass, call `prepare_episode` under the existing project lock. Reuse its content-addressed renderer inputs and ordered shot verification. Record the preparation identity and verify the prepared storyboard, assembly manifest and referenced asset bytes. The batch produces verified renderer-ready packages. It consumes outputs from the existing provider workflows, which retain their own GPU admission, cleanup and recovery.

## Checkpoints and CLI

Use immutable templates and batch plans with an atomically replaced checkpoint under a managed `.production/` project directory. Record each episode's pending, waiting, preparing, prepared or failed state, pinned evidence, resulting preparation identity and bounded error or recovery code. Persist the intent to prepare before dispatch. If interrupted after the orchestrator published its content-addressed package but before the checkpoint advanced, reconcile and reuse the verified package on resume. Prepared entries are reverified before reuse. A missing or changed completed artifact stops reuse for that episode and is reported explicitly. The batch processes episodes sequentially and records independent episode outcomes.

Expose local Typer commands with JSON output for template publication, batch creation, evidence binding, status and resume. Approval is recorded through the existing creative, image and speech workflows. The automation runs from an explicit local command.

## Verification

Use a disposable project with two distinct creative revisions and mocked provider artifacts. Verify template and batch identity, approval waiting, rejection of mismatched evidence, sequential preparation, package reuse, interrupted checkpoint reconciliation and failure isolation. Exercise the CLI from a fresh process and run Ruff, mypy and the full pytest regression. Acceptance uses existing local artifacts or test fixtures and requires no live model dispatch.
