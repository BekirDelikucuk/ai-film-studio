# Feature 009 implementation plan

**Status:** Developer approved. See [approval.md](approval.md).

Build a local exporter over released Features 005 and 007 artifacts. Reuse strict JSON, content hashing and guarded project path operations. Copy and verify approved media in an isolated staging directory and publish the package atomically. Keep the edit map separate from CapCut's internal storage.

1. Verify the released baseline, identify the approved pilot assets, and inventory CapCut Desktop read-only.
2. Confirm the officially documented Desktop media and SRT import path. CapCut documents importing UTF-8 SRT as editable captions. It also describes importing a prior project's exported video as flattened media. These sources support a manual fallback and leave native editable timeline import to a separately approved capability review. [CapCut subtitle import](https://www.capcut.com/help/how-to-import-subtitles) · [CapCut project reuse](https://www.capcut.com/help/import-a-previous-project-into-the-current-project)
3. Finalize the manifest and edit-map contracts. Stage media with portable names, track exact frame positions, verify after copying and publish exclusively. Retain authoritative source evidence in the package manifest.
4. Test a fixture export without CapCut. Export the real approved pilot bundle separately. If the reviewed Desktop release is locally available, verify import into a disposable project with operator approval and record the evidence.
5. Report whether an optional automation path is worthwhile. Unknown third-party scripts and updates to existing CapCut drafts require separate review and approval.
