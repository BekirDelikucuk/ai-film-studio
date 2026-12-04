# Quickstart

Use the existing Windows project environment. Do not install dependencies or run GPU tests during normal development.

```powershell
uv run --offline --no-sync pytest -q tests/unit/image_provider
uv run --offline --no-sync pytest -q tests/integration/test_image_provider_integration.py
uv run --offline --no-sync ruff check src tests
uv run --offline --no-sync mypy
```
Use canonical LF snapshot for format verification where Windows checkout translates line endings. At release run full `uv run --offline --no-sync pytest -q`. Do not run `mypy .` because archived output contains duplicate modules.

Run `uv run --offline --no-sync python -m ai_film_studio image --help` for command options. Generation and resource recovery use absolute local paths from `AI_FILM_IMAGE_PYTHON`, `AI_FILM_IMAGE_COMFY`, `AI_FILM_IMAGE_ADAPTER_SOURCE`, and `AI_FILM_IMAGE_MODELS`. Set `AI_FILM_IMAGE_PORT` to the reviewed port when it differs from 8188. The isolated research runtime uses 8189.

Put the independently pinned model profile JSON under the project root. If a shot uses conditioning, the optional references JSON maps its shot ID to a two-element array containing the reference binding object and its project-relative approval JSON path. Paths passed to `--profile`, `--references`, and `--selection` are relative to the project root.

```powershell
uv run --offline --no-sync python -m ai_film_studio image generate REV --project-root ROOT --expected-content-sha256 HASH --profile profile.json --references references.json
uv run --offline --no-sync python -m ai_film_studio image resume JOB --project-root ROOT
uv run --offline --no-sync python -m ai_film_studio image inspect CANDIDATE --project-root ROOT
uv run --offline --no-sync python -m ai_film_studio image approve CANDIDATE --project-root ROOT --expected-image-sha256 IMAGE_HASH --confirm
uv run --offline --no-sync python -m ai_film_studio image export-bindings REV --project-root ROOT --expected-content-sha256 HASH --selection selection.json
```

The generation command prints the job ID to stderr before execution. Use it to resume the same job. The selection file maps every shot ID to `["candidate-id", "approval-id"]`. Review each candidate before confirming it. Verified candidates, approvals, and exports are stored under the ignored `.images` directory.

For an alternate image, run `image regenerate-shot REV SHOT` with the project root, expected content digest, profile, applicable reference binding, and a new `--operation-id`. Supply only the selected shot in its reference mapping. A confirmed pre-dispatch admission failure permits resume with the original attempt. An unresolved dispatch preserves that attempt and blocks automatic resubmission. After manually restarting or closing the provider and verifying the workstation is idle, use `image recover-resources --project-root ROOT --confirm-provider-restarted`. Recovery clears the shared admission block after archiving evidence. An uncertain shot still requires an explicit new operation.

Controlled hardware acceptance requires at least 8 GiB available RAM, 12 GiB available commit, 3400 MiB free VRAM, 2 GiB free disk, and GPU temperature below 88 °C. Keep Ollama unloaded and run one workload at a time. Disconnected acceptance requires operator-managed network isolation and evidence of route state. Fixture approvals cover automated tests. Pilot image approval requires human review.

The developer approved reduced resource thresholds for the T015 retry. Set `AI_FILM_IMAGE_MIN_COMMIT_BYTES=10630044057` and `AI_FILM_IMAGE_MIN_RAM_MIB=6144` for that invocation. The defaults remain 12 GiB available commit and 8 GiB available RAM.

For the constrained Feature 010 run, the developer authorized adapting the start thresholds to the available resources. The retry uses `AI_FILM_IMAGE_MIN_RAM_MIB=5120` and `AI_FILM_IMAGE_MIN_COMMIT_BYTES=8187281408`. These are the minimum configurable admission values. The defaults and active runtime stop criteria retain the same values.
