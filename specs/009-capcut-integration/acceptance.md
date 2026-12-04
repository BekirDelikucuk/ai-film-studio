# Feature 009 verification

- The Feature 008 release and the approved Feature 005 and 007 assets were verified before packaging. Windows registry inventory reported CapCut Desktop `9.9.0.4252`. The matching version directory and the CapCut launcher were present. No installed project was opened or modified.
- The exporter produced the local portable package and a ZIP under ignored `output/phase-r/signal-from-tomorrow-capcut.zip`. ZIP SHA-256 is `a301fe6653b12235287c789b595cf87a01c1473c64a98c816989edea5559fd85`. All manifest assets were verified from the extracted ZIP bytes. The package contains six selected PNGs, the PCM master, editable-caption SRT, reference MP4, timeline CSV and manifest.
- The timeline contains six 240-frame shots in their original order, for 1,440 frames at 24 fps. The original pilot MP4 retained its verified digest. The archive and its generated assets are excluded from Git.
- Official documentation supports local Desktop SRT import and describes reimporting a previous project's exported MP4 as flattened media. No supported native editable draft import was verified for this release. No external MCP or internal draft writer was installed or executed. A future automation proposal requires a version-pinned, reviewed adapter and a separately authorized disposable-project test. [Subtitle import](https://www.capcut.com/help/how-to-import-subtitles) · [Project import behavior](https://www.capcut.com/help/import-a-previous-project-into-the-current-project)

The actual Desktop import smoke test is pending operator verification in a disposable project. The exported files have passed independent byte and timeline verification.

The package was reopened on 2026-12-05. Its archive SHA-256 matched the release record and all ten manifest assets passed size and digest checks. FFprobe confirmed the extracted reference is 1920 × 1080 at 24 fps, with 1,440 frames and 60 seconds of audio and video. The extracted SRT has cues at 00:20 and 00:50.

The developer approved the local release conditional on the final full regression. The final suite passed 4,419 tests in 476.20 seconds. Ruff lint passed, canonical LF formatting covered 326 Python files, and configured strict mypy checked 168 source files. The release does not assert in-app CapCut import compatibility.
