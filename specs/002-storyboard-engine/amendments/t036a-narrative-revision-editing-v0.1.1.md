# T036A Approval Record and Technical Refinements

**Version:** 0.1.1
**Status:** Developer approved the v0.1.0 amendment with mandatory refinements.
**Base:** [T036A amendment v0.1.0](t036a-narrative-revision-editing-v0.1.0.md)

The developer authorized production implementation, tests, feature-branch
checkpoints and publication of one corrected, unapproved pilot.

## Binding refinements

- The existing GenerationProvenance record accepts null provider fields in
  the runtime and JSON Schema. The stage repository still requires accepted
  provider attempts for outline, allocation and screenplay generation.
  Manual editing uses dedicated v1.0 authorship evidence instead of using
  provider-stage publication or relaxing its checks.
- Atomically reserve the operation directory containing the canonical request,
  intent, authorship evidence and changed source snapshots. The intent binds
  evidence, source manifest and content hashes and the original timestamp.
  Its status alone transitions after the verified child is visible. Published
  revision reads verify the manual evidence and source hashes. No generation
  cache, job or provider attempt participates.
- Treat the operation directory as a dedicated immutable source namespace,
  with narrowly scoped manifest paths for outline, scene allocation,
  screenplay and shot plan snapshots. Unchanged sources retain their
  verified references. Each supplied shot visual entry specifies all three
  visual fields. Shots without entries retain their original visuals.
- Retry only with the same operation ID, parent ID, expected parent hash and
  canonical request. Concurrent writers contend for the existing project lock.
  A caller that receives a busy result can retry with the same operation ID.
  Test concurrency, interrupted publication, postcommit recovery, and
  tampered request, intent, source and evidence records.
- The selected parent is rev-3e4ae287530d4f47a76d45bb3ee87941. Six ordered
  scenes each own one 240-frame shot. Every scene and shot uses Emma
  (character-001) in the Observatory (location-001). Retain beat-001 on
  scene 001, beat-002 and beat-003 on scene 002, and beat-003 on scenes
  003–006. Summarize the investigation-through-revelation arc in the shared
  beat and specify the precise progression in the six scene purposes and
  actions. This topology can represent the editorial sequence.

T046 human approval and T048 release integration remain separate decisions.
