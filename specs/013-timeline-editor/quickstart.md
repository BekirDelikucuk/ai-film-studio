# Run the Timeline Editor

Build the dashboard and start the loopback API with the previously installed API extra.

```powershell
npm.cmd --prefix dashboard run build
uv run --offline --no-sync python -m ai_film_studio.interfaces.local_api_server --project-root C:/path/to/project --dashboard-dir dashboard/dist
```

Open `http://127.0.0.1:8000/` and select **Timeline**. Create a draft with an approved creative revision ID, its content SHA-256 and the verified image export ID. An approved audio plan SHA-256 can populate the initial audio placements. Keep the draft ID to reopen it from another browser.

Change the shot order or duration, select approved audio and set its start frame. Speech moves with its source shot. Other audio starts at an absolute frame. Save the timeline before requesting a preview. If another editor saved first, reload the saved version before applying your changes again.

Render the saved version and follow its status. Play the MP4 in the dashboard or download its SRT. Previews use `output/timeline-preview-*.mp4`. Draft history lives under `.timelines/`. The API can read a historical snapshot with the `version_sha256` query parameter.

To enable shot alternates, add `--timeline-image-profile relative/path/to/profile.json` when starting the server and use the project's existing local ComfyUI configuration. Generate an alternate, review the image, approve it and save the draft to apply that selection. A retry from the same browser keeps its original operation ID and seed.
