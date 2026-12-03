# ADR-0004: Isolated local Kokoro speech runtime

**Status:** Feature 004 design adopted for implementation.

The studio owns revision approval checks, utterance identity, asset publication and timing. An isolated CPU Kokoro process performs synthesis through explicit request/result documents. Its environment pins upstream Kokoro, the CPU PyTorch build, Misaki, the English spaCy model, packaged eSpeak NG and the selected model and voices. The studio's dependency lock remains independent.

The verified model, configuration, voice and runtime artifacts are supplied locally. Before initializing the English pipeline, verify the expected spaCy package is present so Misaki cannot trigger its installer. Supply absolute local voice files to Kokoro and load the checkpoint and configuration by explicit path. The acceptance probe demonstrated the full text-to-wave path with Python network and subprocess audit guards. Operating-system network isolation remains a separate acceptance exercise.

The module publishes speech-only assets. Existing storyboard and renderer schemas remain authoritative at their respective boundaries. Feature 005 decides placement, gaps, mixing and final timeline assembly.
