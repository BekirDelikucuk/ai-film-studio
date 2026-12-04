# ADR 0005 — Loopback REST interface and render job ownership

**Status** Approved on 2026-12-04

Feature 011 introduces a local API alongside the Typer CLI. Both interfaces call the application services in the modular monolith. Use an optional FastAPI adapter served by a single Uvicorn process on loopback. Bind requests to a project root selected at startup.

The API owns a single worker and a small persistent submission record for each accepted render. The record links to the renderer's existing job manifest once its identity is known. On shutdown or restart the API preserves the job records and uses renderer evidence to report terminal or interrupted jobs. The renderer continues to control its own checkpoint and output publication rules. This design allows the API to respond promptly and lets the dashboard poll job status without introducing a separate broker.

FastAPI lifespan manages the worker lifecycle. A durable submission record is needed because the existing renderer owns its own job ID and the HTTP response needs an identity before the work begins. [FastAPI lifespan documentation](https://fastapi.tiangolo.com/advanced/events/)
