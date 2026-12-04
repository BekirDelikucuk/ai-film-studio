# Feature 012 verification

The developer approved the staged scope, local frontend ADR and frontend dependencies. The baseline is `v0.11.0-local-rest-api` at `425c185044b3251cea3880c0ad4d97f4afb649b7`.

- On the target Windows workstation, Node 22.13.1 and npm 10.9.2 resolved the exact frontend dependencies. React 19.3.1, TypeScript 7.0.2 and Vite 8.4.1 are pinned in the lockfile. The production build and TypeScript check passed.
- Five focused backend tests cover the renderer and the dashboard inventory, including static asset scope, project identity without an absolute path, empty storyboard inventory, verified character and audio records, and a changed audio digest.
- Installed Chrome loaded the static dashboard via loopback Uvicorn. Browser checks covered keyboard focus, storyboard validation, a real 24-frame FFmpeg render, job identity after page reload, media inspection, output conflict, inventory empty state and API disconnection feedback.
- Ruff and strict mypy passed. The dashboard runs against the selected local project.
- The read-only inventory check against *The Second Signal* returned 19 managed storyboard revisions, one character profile and 25 approved media results on the first page, with a continuation offset. The full backend regression passed 4,431 tests in 544.67 seconds.
- The developer approved the local release on 2026-12-04. Release tag `v0.12.0-studio-dashboard` identifies the verified implementation.
