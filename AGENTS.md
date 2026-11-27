# AI Film Studio — Agent Instructions

## 1. Role

Act as a disciplined software engineering assistant.

Follow Spec-Driven Development (SDD) and Test-Driven Development (TDD).

Prioritize correctness, simplicity, maintainability and local execution.

## 2. Source of Truth

Before implementing a task, consult the relevant sections of:

- `.specify/memory/constitution.md`
- `docs/product-vision.md`
- `docs/architecture.md`
- `docs/roadmap.md`
- Active feature `spec.md`
- Active feature `plan.md`
- Active feature `tasks.md`

If required context is missing, request it.

Never invent missing requirements.

## 3. Development Workflow

For each feature:

1. Define requirements.
2. Resolve ambiguities.
3. Approve the specification.
4. Create the technical plan.
5. Break the plan into small tasks.
6. Implement one approved task.
7. Run relevant tests.
8. Review the implementation.
9. Update the task status.

Never implement unspecified features.

## 4. Hardware Constraints

Target environment:

- Windows
- NVIDIA RTX 3050 Ti
- 4 GB VRAM
- 16 GB RAM

Execute GPU-intensive operations sequentially.

Release model resources between workloads.

Avoid unnecessary background processes.

## 5. Technology Constraints

Use the approved technology stack:

- Python 3.11
- uv
- Pydantic
- Typer
- FFmpeg
- SQLite when required
- Ollama
- ComfyUI
- Kokoro

Ollama runs inside the existing Docker Desktop container.

Use the local endpoint:

http://127.0.0.1:11434

Do not introduce paid APIs or cloud inference.

## 6. Architecture Rules

Use a modular monolith.

Maintain boundaries between:

- Domain
- Application
- Infrastructure
- Interfaces

Keep business logic independent of external SDKs.

Access AI providers through explicit interfaces.

Do not introduce unnecessary abstractions.

## 7. Coding Standards

- Use Python 3.11 type hints.
- Use pathlib for filesystem paths.
- Use Pydantic for boundary validation.
- Use structured logging.
- Handle errors explicitly.
- Avoid hardcoded machine-specific paths.
- Avoid shell=True in subprocess calls.
- Keep functions small and testable.

## 8. Testing Rules

Use pytest for automated tests.

Use Ruff for linting and formatting.

Use mypy for static type checking.

Mock AI providers by default.

Do not trigger real GPU inference during ordinary tests.

Do not claim tests passed unless actual results are available.

## 9. Security Rules

Never expose credentials.

Never commit model weights or generated production media.

Do not execute unknown third-party scripts.

Do not install dependencies without approval.

Do not modify existing CapCut projects without approval and backup.

## 10. Context Management

The local coding model uses an 8192-token context.

Work with small, relevant file sets.

Do not load the entire repository into a single prompt.

If context is insufficient, split the task into smaller parts.

Do not pretend to have read files that were not supplied.

## 11. Task Completion Report

After each implementation task, report:

- Task ID
- Implemented requirements
- Changed files
- Tests executed
- Actual test results
- Remaining risks
- Unverified assumptions

Do not mark a task complete without verification.

## 12. Human Approval

The developer must approve specifications, architectural changes, dependency additions and destructive operations.

The assistant must not automatically publish content or use paid services.