# Feature 011 technical plan

**Status** Approved on 2026-12-04

## HTTP interface

| Route | Success | Purpose |
| --- | --- | --- |
| `POST /v1/storyboards/validate` | 200 | Validate a project-relative storyboard and return ID, shot count and frame count. |
| `POST /v1/media/inspect` | 200 | Inspect a project-relative media file and return typed media properties. |
| `POST /v1/render-jobs` | 202 | Accept a local render and return its job status URL in `Location`. |
| `GET /v1/render-jobs/{job_id}` | 200 | Return job state, progress, and terminal result or bounded error. |

Use strict Pydantic request and response models. Error responses expose a stable code and bounded description. Missing inputs or job IDs return 404, invalid inputs return 422, protected output or an occupied render worker return 409, and unavailable local tools return 503. A conflict discovered after submission appears in the terminal job result. Response references are project-relative.

## Application integration

Reuse the current storyboard loader, validation bootstrap, FFprobe adapter, render service and job repository. Define a thin API adapter and put durable render submission and status transitions behind an application service. The HTTP job ID exists before work starts. The render service currently generates its own job ID, so persist that identity when the renderer emits it. Keep its manifest authoritative for render progress, recovery and output publication.

The current CLI maps `validate` to `LocalStoryboardLoader` and `build_validation_dependencies().storyboard_validator`, `inspect` to `build_inspection_dependencies().probe`, and `render` to `build_render_dependencies().render_service.render`. Render progress already carries the renderer job ID. `LocalJobManifestRepository.load` reads persisted state, and `RenderRequest.previous_job_id` selects existing recovery evidence.

The application selects one project root at startup. Resolve input and output paths at the adapter boundary and pass them to the existing project layout and render policy. The first version accepts one render at a time through a single local worker. Persist the request, input digest and initial status before returning 202. Read-only requests remain available during rendering. Use atomic job updates and reconcile nonterminal jobs on restart against existing renderer evidence. Interrupted jobs retain a status and links to recovery evidence. Automatic restart of interrupted work is outside this increment.

## Verification

Write tests before implementation for the route contracts, path scope, render admission and status after worker interruption. Use injected fakes for routine tests, then run a disposable FFmpeg fixture end to end through the API. Run the CLI regression and verify that importing the existing CLI still works with the optional API dependencies absent.

## API dependencies

The optional `api` extra resolves FastAPI 0.165.1 and Uvicorn 0.55.0 in `uv.lock`. The existing CLI imports without the extra. The API disables FastAPI's native telemetry and confines the launcher to IPv4 loopback.

- FastAPI application lifecycle for worker ownership and shutdown. [FastAPI lifespan documentation](https://fastapi.tiangolo.com/advanced/events/)
