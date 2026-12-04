# Prepare an episode batch locally

Put the template and plan JSON files inside the selected project. A template can start with `{"name":"Season one"}`. Its defaults select the existing single-revision episode preparer and existing MP4 output profile. Publish the template to obtain its digest.

```powershell
uv run --offline --no-sync ai-film-studio production publish-template template.json --project-root .
```

Create a plan with `template_sha256` and an ordered `episodes` array. Each episode has an `episode_id`, `revision_id` and `content_sha256` from an existing creative revision. The revision can be awaiting approval when the plan is created. Optional inline `binding` records use the same fields shown in the status output.

```powershell
uv run --offline --no-sync ai-film-studio production create plan.json --project-root .
uv run --offline --no-sync ai-film-studio production status BATCH_SHA256 --project-root .
uv run --offline --no-sync ai-film-studio production resume BATCH_SHA256 --project-root .
```

Record the creative approval and prepare the image and speech evidence using the existing commands. Bind those inputs before resuming. The bind command also records the exact SHA-256 of the speech approval JSON.

```powershell
uv run --offline --no-sync ai-film-studio production bind BATCH_SHA256 EPISODE_ID --image-export EXPORT_ID --speech-job JOB_ID --speech-approvals approvals.json --project-root .
```

| Result | Meaning |
| --- | --- |
| `waiting` | The exact creative approval, asset binding or upstream asset evidence is still needed. Record it through the corresponding local workflow, then resume. |
| `preparing` | The preparation intent is durable. Resume to check or finish the content-addressed package. |
| `prepared` | The episode package and its verified asset digests are recorded. Its storyboard is at `.episode/preparations/ASSEMBLY_SHA256/storyboard.json`. |
| `failed` | Evidence or a prepared package could not be verified. Status includes the pinned inputs and reason. Restore the expected evidence and resume, or use a new plan with different inputs. |

The resume command prints the checkpoint and returns exit code 1 if any episode failed. Episode failures leave other episodes eligible for preparation. Templates and batch state live under `.production/`. Provider jobs and production media remain in their existing project locations.
