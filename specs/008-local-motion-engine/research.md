# Motion benchmark baseline and experimental proposal

## T001 and T002 evidence

Local main and the Feature 007 tag resolve to `9b5cacd`. Inventory showed the two existing ComfyUI installations and the reviewed SD 1.5, VAE, IP-Adapter and CLIP Vision assets. No motion module or approved experimental node pack was found in the inspected model inventory. NVIDIA reported RTX 3050 Ti Laptop GPU, 4,096 MiB total VRAM, 3,896 MiB available and 39 °C at the inventory sample. This is an idle sample.

The benchmark uses approved pilot shot 005 and its existing zoom-in direction. The selected PNG and image approval were verified before copying the exact bytes to a separate renderer project. A 72-frame, three-second excerpt rendered in 12.075 seconds. Independent FFprobe counting and full FFmpeg decoding verified 1920×1080 H.264 at 24 fps. Preview SHA-256 is `db9f32097587ea47d368a6475820279880f00535e327f9c910d7d3f565e1c4c8`. No AI GPU inference occurred. Preview and report are under ignored `output/phase-q/t002-motion-baseline/`.

## T003 approval proposal

Use **AnimateDiff Evolved with SD 1.5 img2img** as the single candidate. The node publisher documents sliding-context sampling and support for the SD 1.5 AnimateDiff motion modules. This is a plausible fit to evaluate because the project already has a reviewed SD 1.5 stack and context windows limit the number of latents sampled together. This is an inference and does not establish feasibility on 4 GB. [ComfyUI AnimateDiff Evolved](https://github.com/Kosinkadink/ComfyUI-AnimateDiff-Evolved)

| Asset | Proposed pin |
|---|---|
| Node source | `Kosinkadink/ComfyUI-AnimateDiff-Evolved` commit `9257651221002dcba0a12f9cff37e1944e58fb60` |
| Motion module | `guoyww/animatediff` snapshot `fdfe36afa161e51b3e9c24022b0e368d59e7345e`, file `mm_sd_v15_v2.ckpt`, 1,817,888,431 bytes, SHA-256 `69ed0f5fef82b110aca51bcab73b21104242bc65d6ab4b8b2a2a94d31cad1bf0` |
| Existing base model | The locally pinned Feature 003 Realistic Vision SD 1.5 checkpoint and VAE |
| Input | Approved shot 005 still with its original digest and identity |

The source review must check compatible node interfaces, imports, license notices and tensor-only checkpoint loading before starting a live session. The motion module uses a checkpoint container, which must be loaded only by a reviewed weights-only path. Use an isolated experimental copy of the existing ComfyUI runtime, with no changes to the reviewed still-image installation. Stage only local inputs and extract frames through an allowlisted workflow. Proposed first-run bounds are 512×288, 24 generated frames at 8 fps, and a context window of 8. Verify native output and record any 24 fps preview conversion separately. Existing admission, timeout and cleanup boundaries remain in force.

The official Wan2.1 native image-to-video workflow uses a 14B model and additional assets. It was excluded from this first comparison given the target memory and lack of compatible local artifacts. [ComfyUI Wan2.1 support](https://blog.comfy.org/p/wan21-video-model-native-support)

The publishers provide license material for the [node source](https://github.com/Kosinkadink/ComfyUI-AnimateDiff-Evolved/blob/9257651221002dcba0a12f9cff37e1944e58fb60/LICENSE) and [motion checkpoint](https://huggingface.co/guoyww/animatediff/blob/fdfe36afa161e51b3e9c24022b0e368d59e7345e/mm_sd_v15_v2.ckpt). Those sources do not resolve the rights of the full combination. The proposed test is local and noncommercial. No checkpoint or node pack was downloaded during this preflight.

## T003–T005 execution

The developer approved the pinned source, checkpoint and one bounded GPU test. The source clone resolves to the requested commit and the checkpoint's size and SHA-256 match the publisher metadata. Static PyTorch checkpoint inspection returned no globals outside the default safe set. The reviewed node loader calls ComfyUI's weights-only loader. No production model or dependency file changed.

The runner created an isolated ComfyUI base directory and checked the node inventory and pinned weights. The controlled live command refused startup under the existing 8,192 MiB RAM and 12 GiB available commit gates. It sampled 6,719 MiB available RAM, 10,356,854,784 bytes available commit, 3,904 MiB free VRAM, 47 °C and 137,780,445,184 bytes free disk. The refusal is recorded in `output/phase-q/t003-animatediff/benchmark-refused-20261203T215754844196Z.json`. No provider process or GPU inference started. Motion visual quality and hardware feasibility beyond admission remain unverified.

The verified baseline remains playable. The time and resource measurements above describe different operations and do not represent an AnimateDiff throughput measurement.

## Approved resource retry

The developer authorized lower startup memory gates on 2026-12-04. The retry set 6,400 MiB available RAM and 9.25 GiB available commit for the motion benchmark only. Runtime temperature, free VRAM and emergency commit limits retained their existing values. Preflight sampled 6,986 MiB RAM and 10,204,663,808 available commit bytes and admitted the owned process.

ComfyUI recorded 61.73 seconds for its prompt. It wrote 24 PNGs before live API acceptance rejected the reported frame inventory. The original API response was not retained by that version of the runner. The runner now saves response evidence before checking the count, order, filenames and local output fields. The attempt therefore remains uncertain in the shared admission journal.

All 24 PNGs independently passed exact order, bounded full decode, 512×288 RGB dimensions and workflow metadata verification against the original source digest. They were encoded as a three-second diagnostic preview, converting 24 native frames at 8 fps to 72 display frames at 24 fps. The preview fully decoded and its SHA-256 is `6f3203ac4a2f84bea77ef1676197b9d9bfcd2c6a809aa15d413c0db4d319a6c2`. The sampled peak GPU temperature was 80 °C. Minimum free VRAM was 1,027 MiB, minimum available RAM was 3,528 MiB and minimum available commit was 1,899,180,032 bytes. The monitored port no longer listens. The preview and report are in the ignored experimental directory and are not production assets or a substitute for verified terminal API evidence.

## Regression

The full suite passed 4,414 tests in 480.89 seconds. Repository-wide Ruff lint passed, canonical LF formatting checked 321 Python files, and configured strict mypy checked 164 source files. The original pilot MP4 remained byte-identical. Release authorization or an explicitly authorized retry remains a developer decision.

## Verified comparison

The developer approved resource recovery and one new verification run on 2026-12-04. Recovery archived the prior uncertain resource record before the new attempt. Attempt `attempt-61b67e3ba87d423baa2aacbde2e49eba` completed with successful API history, ordered output inventory, terminal queue verification, and verified process cleanup. The retained history identifies the earlier incompatibility: current ComfyUI adds an image `metadata` object to its frame records. The runner checks the exact required filename, path, type and order while permitting informational fields. It verifies media bytes separately.

ComfyUI reported 60.72 seconds for the prompt. The owned session, including startup and cleanup, took 94.875 seconds. Sampled maximum temperature was 80 °C. Minimum free GPU memory was 1,023 MiB, minimum available RAM was 3,416 MiB, and minimum available commit was 2,131,468,288 bytes. Neither monitored provider port was listening after cleanup.

The 24 native 512×288 PNGs independently passed metadata and media checks. The decoded three-second 24 fps preview contains 72 display frames from the 8 fps sequence. Its bytes match the independently recovered diagnostic preview. The preserved attempt history, resource samples, preview, and `verified-preview-report.json` are under ignored `output/phase-q/t003-animatediff/`. The original 60-second pilot retained its recorded SHA-256.

On 2026-12-04 the developer approved the preview digest `6f3203ac4a2f84bea77ef1676197b9d9bfcd2c6a809aa15d413c0db4d319a6c2` as the experimental comparison output and authorized local release conditional on the final full regression. The preview approval has experimental scope. The previously approved pilot and commercial use status remain separate.

The final full regression passed 4,416 tests in 473.21 seconds. Ruff lint passed, canonical LF formatting covered 321 Python files, and strict mypy checked 164 source files. The annotated tag records the verified local release.
