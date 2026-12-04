# Run the Studio Dashboard

From the repository root, build the dashboard and start the loopback service. Replace the project path with a local project that contains an `assets/` directory.

```powershell
npm.cmd --prefix dashboard ci --ignore-scripts
npm.cmd --prefix dashboard run build
uv sync --extra api
uv run --offline --no-sync python -m ai_film_studio.interfaces.local_api_server --project-root C:/path/to/project --dashboard-dir dashboard/dist
```

Open `http://127.0.0.1:8000/`. The storyboard and media fields accept project-relative paths. The output field is relative to the project's `output/` directory. The dashboard remembers the most recently submitted render job for the active project in the browser.

To develop with live updates, start the same API at its default loopback port, then run `npm.cmd --prefix dashboard run dev` in a second terminal. Vite forwards `/v1` to the local API.
