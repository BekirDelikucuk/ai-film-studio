# T001 pilot input verification

The Feature 004 release tag and local main resolved to `eb1fbfe`. The pilot source was reread using the Feature 002 creative approval boundary. The approved revision is `rev-bf8062fd201f4ebaa347f8bc9ec4cf21`, with content SHA-256 `ff2f11a3c9d5a4fd4aa36ca8e1ae6148b1afb416993abb6a7975b2c9a0dd93fa` and approval ID `approval-c551d074bf6b4e49b78ca02f3a36a2a9`.

The six-shot image batch `job-50d008715a044a639e811ad131cfe2d7` was reread through the candidate store. Each candidate passed PNG, digest, request, and source identity verification. These are the proposed selections for developer review.

| Shot | Candidate ID | Frames | Camera motion |
|---|---|---:|---|
| 001 | `candidate-76e16d64524c42ada2b55f7012f034ac` | 240 | static |
| 002 | `candidate-4f8b96f59c874fc5b021fdc7fa39c80b` | 240 | static |
| 003 | `candidate-ae1eb28e40b74141b2934407321d7e41` | 240 | static |
| 004 | `candidate-8060ecdd6a884c7692f6f999563f9cc0` | 240 | static |
| 005 | `candidate-ec247a6797864bdda0ec7ea7f99c9316` | 240 | zoom_in |
| 006 | `candidate-81cfae2acec646f7b9292aa4be3fb824` | 240 | static |

Speech job `job-ac063b85330847f499451eb60d77927c` matches the approved revision and all six source shots. Each of the two recorded Emma WAV approvals was checked against actual clip bytes and the exact source text. Both clips passed the renderer's WAV validator with the original 240-frame shot budget. No speech is required in the other four shots.

T002 requires explicit approval of the proposed images before creating immutable image approvals and exporting the binding manifest.
