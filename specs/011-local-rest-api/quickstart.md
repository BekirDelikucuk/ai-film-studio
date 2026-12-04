# Run the local REST API

Install the optional API dependencies into the existing project environment.

```powershell
uv sync --extra api
uv run --offline --no-sync python -m ai_film_studio.interfaces.local_api_server --project-root C:/path/to/project
```

Start with a local project that has an `assets` directory. The server uses `127.0.0.1:8000` by default. Pass `--port` to choose another port. The interactive HTTP documentation is at `http://127.0.0.1:8000/docs`.

```powershell
$base = 'http://127.0.0.1:8000'
$validate = '{"path":"storyboard.json"}'
Invoke-RestMethod "$base/v1/storyboards/validate" -Method Post -ContentType application/json -Body $validate
$render = '{"storyboard":"storyboard.json","output":"episode.mp4"}'
$response = Invoke-WebRequest "$base/v1/render-jobs" -Method Post -ContentType application/json -Body $render
Invoke-RestMethod "$base$($response.Headers.Location)"
$inspect = '{"path":"output/episode.mp4"}'
Invoke-RestMethod "$base/v1/media/inspect" -Method Post -ContentType application/json -Body $inspect
```

Poll the returned location until the render reaches a terminal state. The API stores job records under `.api-jobs`, and the renderer retains its own manifests and output artifacts. After an interrupted job, the status retains the known renderer job ID for recovery evidence. An existing output or an occupied render worker returns a conflict.

Install the `api` extra before running full-project mypy or the API tests. The CLI remains available in the base environment.
