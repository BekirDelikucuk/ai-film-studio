# Feature 003 acceptance evidence

## Software verification

- **T001–T008:** Reconciled the approved package against branch `003-local-image-provider` and baseline `e8db311f8ef03031cc5ead978c6af81aaf46a08b`. The three research artifacts match the recorded hashes. Reviewed the storyboard validation, revision, resource, and CLI boundaries. Added runtime composition and its no-startup test. The initial Image Provider suite passed 81 tests.
- **T009–T013:** Verified sequential batch generation, durable job resume, persistence of uncertain attempts, recovery, explicit approval and export, and CLI access. The six-shot test interrupts between candidate publication and checkpoint replacement, reuses both published candidates, and issues exactly four more fake HTTP submissions. The exported fixture validates with the existing renderer models and preserves 1,440 frames and source shot order.
- **T014:** Compared all four public schemas against their runtime models, including nested records. Exercised local path safety, corrupted media, shared ownership, release evidence, loopback transport, and faults around dispatch and publication. Verified model digests at batch boundaries and file identity before and after each shot. These controls assume a trusted single-user workstation and cooperative provider clients.

The focused suite passed **117 tests** across image unit tests, reciprocal storyboard resource tests, and image integration. Repository-wide Ruff lint passed and configured strict mypy reported no issues in **135 source files**. Ruff format passed on a canonical LF copy. The direct formatting check on the Windows checkout reports CRLF conversion differences in existing files.

An early full regression passed **4,376 tests** in 483.77 seconds. It began before the last T014 checks were added. The later focused run covers those changes. Final full regression sign-off remains part of T016 after live acceptance.

## Hardware preflight

The developer authorized controlled local GPU generation on 2026-12-03. The historical research profile was reconstructed from pinned evidence and verified against the local runtime, adapter, package inventory, and model files. The copied creative project independently verifies the approved original revision, its 1,440-frame storyboard, and the limited-scope Emma reference.

The first admission sample reported 4,939 MiB available RAM, 8,776,372,224 bytes available commit, 3,900 MiB free VRAM, GPU temperature 47 °C, and 143,104,704,512 bytes free disk. The approved RAM and commit gates refused admission before provider launch. Sample and verified inputs are under ignored `output/phase-l/t015-image-provider/`.

After the full regression exited, a second sample reported 5,081 MiB available RAM and 8,955,379,712 bytes available commit. Both remained below the approved thresholds of 8,192 MiB and 12 GiB. ComfyUI was not launched for acceptance.

**T015 partially verified.** The developer authorized a retry with 6 GiB available RAM and 9.9 GiB available commit. The first shot produced a diagnostic PNG, but the runtime rejected workflow metadata because ComfyUI serialized three numeric inputs as floats. The workflow now submits those inputs as floats. The original attempt stays uncertain, with its evidence preserved.

After operator-confirmed resource recovery, job `job-50d008715a044a639e811ad131cfe2d7` completed six sequential 1024×576 candidates on the RTX 3050 Ti. All six candidates were reread and verified. Per-shot runtime including startup and cleanup was 45.03–45.84 seconds. The sampled peak temperature was 72 °C, minimum free VRAM was 901 MiB, minimum available RAM was 3,441 MiB, and minimum available commit was 2,995,879,936 bytes. All six sessions recorded successful cleanup, and no monitored provider port was listening after the batch. Evidence is in ignored `output/phase-l/t015-image-provider/six-shot-acceptance.json`. SC-001 passed. Human image approval and commercial rights remain unresolved.

The separate one-shot input is prepared. The local acceptance runner checks physical adapter and default-route state before starting, samples both during inference, and records them again after the child exits. The network-connected guard was verified against active Wi-Fi and refused launch. Route observations are sampled evidence.

An operator-isolated attempt reached preflight and failed before provider launch with invalid bounded JSON evidence. The CLI reported an error but returned zero, which caused the acceptance runner to look for a candidate that did not exist. The CLI now returns a nonzero integer on failure, the runner checks checkpoint completion, and PowerShell telemetry emits explicit UTF-8.

The follow-up isolated operation `offline-20261203t201239755513z` recorded no connected physical adapters or active default routes. It exited with status 1 when resource admission refused to start the provider. The developer deferred the disconnected generation criterion for this release on 2026-12-03. SC-004 remains unverified.

On 2026-12-05 the developer elected to skip the physical disconnection check and requested a run with lower start thresholds. The connected smoke run used 5,120 MiB available physical RAM and 8,187,281,408 bytes of commit headroom as its admission thresholds. Job `connected-12cee3e986914c35a78b1337a21d72ab` produced verified candidate `candidate-0591be8036ca43b49e1fafc3edd4b6fb` at 1024 × 576. The runtime recorded 93.33 seconds and verified cleanup. A follow-up listener check found both provider ports free. The threshold overrides applied to this invocation.

**T016 passed.** The final full suite passed 4,386 tests in 465.69 seconds. Ruff lint passed. Canonical LF formatting passed on 282 files, and strict mypy passed on its configured scope of 135 source files.

**T017 authorized.** On 2026-12-03 the developer approved the release commit, local main integration, and annotated `v0.3.0-local-image-provider` tag with SC-004 deferred. The annotated tag records the verified release target.
