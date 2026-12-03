# Requirement Traceability

Software and hardware evidence is recorded in [acceptance.md](acceptance.md). SC-001 and SC-005 passed. The developer deferred SC-004 after the isolated run refused admission. Successful disconnected generation remains unverified.

| Requirements | Tasks | Evidence |
|---|---|---|
| FR-001–003 | T002–T004,T008 | verified input, prompt and reference tests |
| FR-004–006 | T002,T004,T006 | model identity, transport, workflow tests |
| FR-007–008 | T006,T007,T010 | ownership, resource guard, timeout and recovery tests |
| FR-009–010 | T005,T006,T008 | media, metadata and atomic publication tests |
| FR-011 | T009,T010,T013 | interruption, reuse, uncertain dispatch tests |
| FR-012–013 | T011–T013 | review, export and CLI integration |
| FR-014–015 | T002,T005–T008,T014 | provenance, path/security and resource evidence |
| FR-016 | T014–T017 | opt-in real verification, regression and release |
| SC-001/004 | T015 | six-shot and disconnected provider evidence |
| SC-002/003/006 | T013,T014 | fake integration, recovery and approval checks |
| SC-005 | T016 | actual quality gates |
