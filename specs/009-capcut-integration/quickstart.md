# Manual CapCut Desktop import

Export a new portable package from the verified project inputs:

```powershell
uv run --offline --no-sync python -m ai_film_studio editor export request.json --project-root ROOT --name pilot-capcut
```

The JSON request includes `image_export_id`, `speech_job_id`, `speech_approvals`, `audio_plan_sha256`, `reference_video`, and `reference_video_sha256`. Put the request inside the project root. The export appears in `.editor-exports/pilot-capcut/`. The manifest and CSV document the intended timeline. They are studio documents used to reconstruct the edit manually.

1. Extract the bundle and open a new disposable local CapCut Desktop project. Keep existing drafts unchanged.
2. Import `media/reference.mp4` for the fast playback check. For an editable reconstruction, instead add the six PNGs in `timeline.csv` order, apply their listed durations and place `media/master.wav` at the timeline start. For this package each still lasts ten seconds. Shot 005's `zoom_in` is an instruction for manual editing. Compare it with the reference MP4.
3. For the reference-video check, use the embedded reference audio or mute it before adding the standalone master. Playing both at once doubles the audio.
4. Import `media/subtitles.en.srt` from **Captions → Add Captions** and confirm that its two English captions appear as editable blocks around 20 and 50 seconds. Record any version-specific difference in label or menu layout. [CapCut Desktop subtitle import](https://www.capcut.com/help/how-to-import-subtitles)
5. Verify playback, a 60-second timeline, 1920×1080 output at 24 fps, and the alignment of the two lines. This inspection is separate from opening an existing CapCut draft.
