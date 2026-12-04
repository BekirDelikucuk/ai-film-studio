# Feature 012 — Studio Dashboard

**Status** Functional scope, technical plan and frontend dependencies approved on 2026-12-04.

**Baseline** Feature 011, `425c185044b3251cea3880c0ad4d97f4afb649b7`

The roadmap calls for a local React and TypeScript dashboard for project management, storyboards, characters, assets and render jobs. Feature 011 currently exposes storyboard validation, render submission and status, and media inspection for one project selected at server startup.

## Approved scope

| ID | Requirement |
| --- | --- |
| FR-001 | Show the active local project and organize the dashboard around storyboard, assets, characters and render activity. |
| FR-002 | Validate a project-relative storyboard and show its shot and frame counts using the released API. Provide clear loading, success, validation and connection states. |
| FR-003 | Submit a renderer job, follow the returned job identity and show progress, completion, interruptions and output conflicts. Preserve access to the job status after a page reload. |
| FR-004 | Inspect a completed output or other project-relative media using the released API and show its video and audio properties. |
| FR-005 | Add read-only project inventory views for managed storyboards, character profiles and approved media. The platform must obtain these records through scoped API endpoints. |
| FR-006 | Run locally with a loopback frontend and API. Keep input handling, approvals, media validation and render decisions in the backend. |

## Approved delivery order

1. Deliver a working render dashboard against the four released API routes. The operator uses a project already selected on the server and can provide project-relative paths.
2. Add read-only discovery endpoints and inventory views for storyboards, characters and approved media, using the existing local metadata. Project creation and write workflows need their own scope decision.

Timeline editing stays in Feature 013. The dashboard should support keyboard navigation and readable status feedback.

## Acceptance

- From the dashboard, a user validates a fixture storyboard, starts a render, reloads the page and observes the same job reach completion.
- The dashboard shows the completed video and audio properties from media inspection. A conflicting output produces a clear error while preserving the existing file.
- Managed storyboard, character and media views draw from one local project and display verified records or an appropriate empty state.

## Approved technical decisions

- The developer approved the frontend build and dependencies, dev proxy and read-only inventory routes described in the [technical plan](plan.md).
