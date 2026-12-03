# Feature 004 implementation plan

**Status:** Developer approved. See [approval.md](approval.md).

## Design

Use the existing Windows Python 3.11 project and modular monolith. Propose a `speech_provider` bounded context with strict Pydantic documents, an application service over explicit synthesis, creative-input and storage ports, infrastructure adapters and a lazy Typer command group. Keep provider packages out of domain and application modules.

- **Creative input.** Reuse Feature 002 revision and approval verification. Speech comes from ordered creative shots and their validated `SpeechItem` objects. A null speaker is reserved for narration. Source categories such as radio or offscreen dialogue stay attached to the original speech and have no effect on the voice assignment.
- **Provider.** Start by evaluating upstream Kokoro in an isolated Python environment with an explicit CPU device. Compare options only if the reference runtime cannot satisfy Windows, offline or bounded-operation requirements. An owned subprocess is the provisional adapter boundary. Document the exact interpreter, packages, phonemizer, model revision, permitted voices, hashes and startup behavior before implementation. Resolve any implicit download paths in the selected runtime during preflight.
- **Audio.** Clip files use the approved WAV format and are staged locally before publication. Validate media, reject nonfinite/invalid samples and compute duration from actual PCM frames. Use integer arithmetic for budget reporting. At 24 kHz and 24 fps, a frame corresponds to 1,000 audio samples. Sum line samples per shot for the speech-only fit result. Feature 005 adds any gaps or additional mix timing and validates the final composite separately.
- **Storage.** Propose project-local `.speech/` storage for immutable clip evidence and manifests, plus atomic job checkpoints under the existing project lock. Canonical request identity includes the exact text, revision/approval/shot/speech identities, pinned provider and voice digests, and output parameters. Verify audio bytes and metadata before reuse. Reconcile publication and checkpoint crashes with deterministic persisted request identities. Keep logs and generated media outside Git.
- **Execution.** Run a single bounded synthesis job at a time. Avoid GPU initialization. Recheck memory and process ownership during runtime evaluation. Introduce any new dependency, architectural change or cross-provider coordination only with developer approval.
- **CLI.** Propose `speech generate`, `speech resume` and `speech inspect`. Final arguments, schemas, exit-code mapping and path policy are part of the design approval checkpoint. Use established CLI failure and path conventions.

## Upstream evidence and open checks

Kokoro's upstream demonstration uses 24 kHz audio and distinguishes American and British English voice codes. The publisher identifies the model weights as Apache-2.0. Its documented setup mentions Misaki and eSpeak NG. These are upstream capabilities. The exact Windows CPU runtime, offline phonemization, pinned package set, artifact licenses and target-machine performance still need verification. [Kokoro runtime](https://github.com/hexgrad/kokoro) · [Kokoro model card](https://huggingface.co/hexgrad/Kokoro-82M)

The repository has no Kokoro or inference stack declared in `pyproject.toml`. The existing renderer WAV validator accepts mono PCM at 24 kHz and checks duration against source video frames. Reuse that validation boundary in compatibility tests.

## Gates

Approve requirements and architecture first. Then approve specific runtime artifacts and dependencies, and complete the target-host evaluation. Close any resulting contract decisions before implementing the sequential task list. Record actual mocked, CPU and disconnected test results, followed by human listening review and separate release authorization.
