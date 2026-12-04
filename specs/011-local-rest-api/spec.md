# Feature 011 — Local REST API

**Status** Functional scope, technical plan and optional API dependencies approved on 2026-12-04.

**Baseline** Feature 010, `e9290ae390a7a595cca61e0bdc8bef3c00c09995`

The roadmap calls for exposing existing application use cases through FastAPI. The API is a second interface to the modular monolith. Media validation, rendering, recovery and creative approvals continue to use the existing application rules. The API must run locally on the target Windows workstation.

## Approved first increment

| ID | Requirement |
| --- | --- |
| FR-001 | Provide a versioned loopback HTTP interface for a single project root selected when the API starts. Requests identify project-relative inputs. |
| FR-002 | Expose storyboard validation and media inspection with structured responses and bounded error details. Use the same validation and inspection application services as the CLI. |
| FR-003 | Accept renderer jobs and expose their status. Use existing render job identity, persistence, output protection and recovery. HTTP requests do not wait for the full render. |
| FR-004 | Preserve CLI behavior and the current local dependency composition. Starting the API and using read-only endpoints do not launch inference providers. |
| FR-005 | Test the API with disposable local projects and fake provider dependencies. Cover successful operations, malformed input, project-path boundaries, output conflicts, and job state after interruption. |

## Acceptance

- A local client validates a fixture storyboard, starts a render and follows it through completion using the API. The media inspector reports the expected output profile and frame count.
- An invalid request and a conflicting output produce stable HTTP errors without changing existing output. Project-path handling is enforced by the same project boundaries as the CLI.
- Renderer recovery evidence remains readable after an interrupted job. Existing CLI and production regressions pass.

## Approved technical decisions

- The developer approved the local interface architecture and the optional FastAPI and Uvicorn dependencies. See the [technical plan](plan.md) and [ADR](../../docs/adr/0005-local-rest-interface.md).
