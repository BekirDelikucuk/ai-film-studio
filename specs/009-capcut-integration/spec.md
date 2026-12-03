# Feature 009: CapCut Integration

**Status:** Developer approved. See [approval.md](approval.md).

**Baseline:** `7efde0018a187a10f99755f7dddda9dbf003a972`

## Objective

Make an approved local episode easy to reconstruct and edit in CapCut Desktop by exporting verified media and a clear edit map. Investigate automatic editable timeline import as a separate compatibility workstream. Preserve the existing production pipeline and the approved pilot.

## Proposed requirements

| ID | Requirement |
|---|---|
| FR-001 | Package the selected approved stills, approved speech or audio master, English SRT, and reference MP4 with a portable manifest. Copy only explicitly selected assets and verify hashes before and after staging. |
| FR-002 | Provide a frame-based edit map with shot order, start/end, duration, original camera motion, subtitle and audio references, resolution and frame rate. Use project-relative portable paths throughout the package. |
| FR-003 | Publish the export exclusively to a new locally authorized folder. Reject unsafe paths, mismatched assets and existing conflicting destinations. Keep the source episode and all existing editor drafts unchanged. |
| FR-004 | Provide a manual Windows Desktop workflow and verify it in a disposable project if a supported local CapCut installation is available. Record actual CapCut version and whether media and editable captions import as expected. |
| FR-005 | Review any proposed MCP or native-draft automation independently. A version-pinned disposable-project test and developer authorization are required before attempting that route. |

## Decisions for approval

- Make the verified manual export package the first delivery. A file in the studio's edit-map format describes the intended edit. Automatic consumption requires separate compatibility confirmation.
- Use the approved *Signal from Tomorrow* artifacts for the proof. Human approval and commercial publication rules still apply. CapCut availability must not gate normal local production.
- Keep third-party installation, plugin connections, draft formats and writing to any CapCut project outside the initial implementation. Record the exact missing capability if a disposable Desktop check cannot be performed.

## Acceptance

- The package contains matching media bytes, reconstructible timing, and an importable UTF-8 SRT format with tested paths and collision handling.
- The original pilot and approved source artifacts maintain their previously recorded hashes.
- Manual Desktop verification and any automation feasibility outcome are recorded separately. Tests pass without CapCut installed.
