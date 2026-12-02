# Storyboard Engine Quickstart

Run the commands on Windows from the repository root with the locked project
environment already installed. Generation uses the local Ollama service at
`http://127.0.0.1:11434` and the configured, digest-verified `llama3.2:latest`
model. Run GPU workloads sequentially. The storyboard commands produce
creative JSON for review. Feature 001 renderer input still requires authorized
local media assets.

## Prepare a project

Create an existing local project directory and save this example as
`brief.json` in that directory. Substitute your actual project root in the
commands below.

```json
{
  "schema_version": "1.0",
  "episode_id": "signal",
  "title": "Signal",
  "premise": "At an isolated station, a technician hears her own voice on a transmission from the future.",
  "genre": "Science fiction",
  "tone": "Tense",
  "language": "en",
  "target_duration_frames": 1440,
  "target_shot_count": 6
}
```

```powershell
$project = 'C:\AI\projects\storyboard-pilot'
uv run --offline --no-sync python -m ai_film_studio storyboard validate brief.json --project-root $project
uv run --offline --no-sync python -m ai_film_studio storyboard generate brief.json --project-root $project
```

`generate` prints JSON with `job.job_id`, `job.execution_id` and revision
metadata. Use `--no-cache` to bypass stage cache reuse. Stage persistence and
attempt evidence still apply. The context budget can reject a long valid brief
or source group. Shorten the brief while retaining the essential creative
constraints, then start a new job if the input changed.

## Inspect, edit, regenerate and approve

Use the identifiers and content hash from successful generation or inspection.

```powershell
$jobId = 'JOB_ID'
$revisionId = 'REVISION_ID'
$contentHash = 'CONTENT_SHA256'
uv run --offline --no-sync python -m ai_film_studio storyboard inspect $jobId --project-root $project
uv run --offline --no-sync python -m ai_film_studio storyboard inspect $revisionId --project-root $project
uv run --offline --no-sync python -m ai_film_studio storyboard validate "creative/revisions/$revisionId/creative-storyboard.json" --project-root $project
```

Copy the storyboard to a separate project-relative file such as `edited.json`.
Edit shot compositions, prompts, camera motions, or frame counts. Preserve
shot identities, order and total frames. Each shot requires at least 24 frames.
The application revalidates speech placement and rejects edits that cannot
preserve source speech.

```powershell
uv run --offline --no-sync python -m ai_film_studio storyboard edit $revisionId edited.json --project-root $project --expected-content-sha256 $contentHash
uv run --offline --no-sync python -m ai_film_studio storyboard regenerate-shot $revisionId shot-001 --project-root $project --expected-content-sha256 $contentHash --instruction "Use softer lighting."
uv run --offline --no-sync python -m ai_film_studio storyboard approve $revisionId --project-root $project --expected-content-sha256 $contentHash --confirm --note "Reviewed the creative revision."
```

Editing and regeneration create new unapproved revisions. To approve a child
revision, inspect and review that child, then supply its identifier and hash.
Approval is independent of commercial model authorization.

## Correct a narrative revision

Prepare a versioned narrative request using the
[narrative edit request schema](contracts/narrative-edit-request.schema.json).
Supply the revised outline prose and every existing beat, scene purpose,
scene action, emotional state and ordered speech list. For each optional
shot visual edit, supply the composition, visual prompt and camera motion.
Keep all existing identities, relationships and shot durations.

```powershell
$operationId = "edit-" + [guid]::NewGuid().ToString("N")
uv run --offline --no-sync python -m ai_film_studio storyboard edit-narrative $revisionId narrative-edit.json --project-root $project --expected-content-sha256 $contentHash --operation-id $operationId
```

Save the operation ID. After an interruption, rerun the same command with
the same operation ID, parent hash and request. The operation creates an
unapproved child and verifies its rebuilt sources without inference. Inspect
the child and use its exact ID and content hash for any subsequent approval.
Structural validation does not guarantee narrative continuity. Review the
reconstructed source chain and the final storyboard together.

## Resume and recover

```powershell
uv run --offline --no-sync python -m ai_film_studio storyboard resume $jobId --project-root $project
```

Resume uses the saved brief and independently verified compatible stages.
A completed job is protected. When exit 6 identifies a committed revision,
inspect it and resume the original job to reconcile technical finalization.

Resource uncertainty blocks new model work. After the uncertain request,
restart local Ollama under operator control and ensure all other clients are
quiescent. The following flag asserts **both** conditions. Recovery inspects
the provider and archives evidence before clearing uncertainty.

```powershell
uv run --offline --no-sync python -m ai_film_studio storyboard recover-resources --confirm-provider-restarted
```

## Records and exit codes

- `creative/revisions/REVISION_ID/` contains the storyboard, revision
  metadata and immutable `sources.json`.
- `creative/approvals/APPROVAL_ID.json` binds explicit review to one revision
  and its exact content hash.
- `.storyboard/` contains original briefs, job history, executions, attempts,
  accepted stages, publication intents, provenance, cache and quarantine.
- `%LOCALAPPDATA%/AI Film Studio/storyboard/` holds cooperative shared
  resource state and recovery evidence.

| Exit | Meaning |
| --- | --- |
| 0 | Success |
| 1 | Generation, persistence or resource-state failure |
| 2 | Invalid input, reference or validation |
| 3 | Local provider or model unavailable |
| 4 | Protected output or identity conflict |
| 5 | Operation deadline exceeded |
| 6 | Revision committed before subsequent failure |
| 130 | Cancelled by the operator |

An `ERROR [CATEGORY]` diagnostic identifies the failure. Keep project
records available for inspection and recovery. File locks coordinate
participating processes under the same Windows account. Unrelated clients
and hostile filesystem changes during an operation are outside the lock's
guarantees.
