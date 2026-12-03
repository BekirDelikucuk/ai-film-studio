# Feature 007 implementation plan

**Status:** Developer approved. See [approval.md](approval.md).

Keep the existing FFmpeg and FFprobe toolchain, Python environment and modular boundaries. Define the audio timeline and subtitle cue rules in pure application/domain code. Reuse existing PCM verification and renderer conventions where their semantics fit. An infrastructure adapter builds a bounded FFmpeg command from validated clips and roles.

- Use source frame positions at 24 fps and integer output sample positions at 48 kHz. One frame is 2,000 output samples. Determine exact duration and verify master length against the approved episode frame count.
- Validate local inputs, pin bytes and stage them before composition. Normalize input format through the established renderer conventions and apply explicit placement and gain. Review the peak measurement and overlap rules before committing the detailed contract.
- Generate SRT from approved speech text and reviewed frame cue intervals. Convert frame boundaries to milliseconds through a single documented rounding rule. Verify serialization separately from audio composition.
- Use distinct versioned plan and output manifests. Publish only after WAV verification and successful SRT validation. Keep the existing renderer and orchestration contracts compatible. Start at fixture scale, then verify with the two approved pilot lines and separately approved local tracks.

No new dependencies, network services, music generation or changes to previously approved visual and speech assets are proposed.
