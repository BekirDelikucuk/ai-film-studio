# ADR 0007 — Versioned timeline drafts

**Status** Accepted on 2026-12-04

The editor creates an immutable sequence of timeline draft versions keyed to a verified creative revision. Drafts record editorial order, frame duration and asset placements. A short project lock and an expected base digest govern changes to the draft head. Existing creative approvals, asset approvals and production outputs retain their own identities.

Preview input derives from a specific saved version. The renderer, audio mixer and media verification retain their established boundaries. Speech uses shot-relative offsets and approved text. Reordering therefore changes its absolute position along with the shot. Absolute non-dialogue placement stays explicit. Targeted generation retains the approved source shot and existing GPU ownership rules.

The existing dashboard and loopback API host the editing workflow. No new runtime or package is proposed.
