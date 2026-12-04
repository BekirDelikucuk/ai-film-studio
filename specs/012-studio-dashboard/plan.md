# Feature 012 technical plan

**Status** Approved on 2026-12-04

## Frontend

Create a React and TypeScript workspace under `dashboard/`. Use Vite for the development server and static build, with TypeScript type checking as a separate build step. Use React, React DOM, their type packages, TypeScript, Vite and the official React plugin. Record the approved versions in the npm lockfile. The workstation has Node 22.13.1 and npm 10.9.2 through `npm.cmd`. Verify the selected package versions against this runtime before installing the lock. [Vite getting started](https://vite.dev/guide/) · [Vite TypeScript support](https://vite.dev/guide/features.html#typescript)

The render view contains storyboard validation, output selection, submission, progress and media inspection. The API remains authoritative for render state. Store the last returned job ID for the current project in browser storage and resume status polling on reload. Stop polling when a job becomes terminal or the view unmounts. Display errors using the backend code and bounded message.

During development, bind the frontend to loopback and proxy `/v1` to the existing loopback API. For the local build, an explicit `--dashboard-dir` launcher option serves the built frontend and API on the same origin. The static directory comes from operator configuration and contains only the frontend build. [Vite server proxy documentation](https://vite.dev/config/server-options#server-proxy)

## Read-only inventory

| Proposed route | Source and result |
| --- | --- |
| `GET /v1/project` | Display name and opaque identity for the startup project. |
| `GET /v1/inventory/storyboards` | Managed creative revision summaries, validated through the revision repository and approval reader. |
| `GET /v1/inventory/characters` | Verified character registry revisions and names with their canonical identities. |
| `GET /v1/inventory/media` | Approved image and audio summaries from verified candidate and asset approval records, with project-relative references and digests. |

Keep inventory scans limited to managed directories under the selected root. Bound page size and sort deterministically. Validate each record through existing storage and approval checks. Show an empty state for an absent store and surface a bounded error for invalid evidence. Dashboard code receives metadata from the API and uses project-relative paths for media inspection.

## Verification

Write backend contract tests for empty and populated inventories, scoping and rejection of inconsistent records. Test the frontend build and type checks, then drive the render workflow in a local browser with a disposable fixture and the real loopback API. Verify keyboard navigation, status persistence after reload, output conflict and API disconnection feedback. Use the existing locally installed browser for the first acceptance check. Add automated browser tooling only if separately approved.
