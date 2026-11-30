"""Real FFmpeg integration tests for ordered audio composition."""

import hashlib
import json
import math
import struct
import wave
from fractions import Fraction
from threading import Event

import pytest

from ai_film_studio.domain.composition import CompositionClip
from ai_film_studio.domain.errors import (
    MediaValidationError,
    OutputExistsError,
    ProcessCancelledError,
    RenderError,
)
from ai_film_studio.domain.models import OutputProfile
from ai_film_studio.infrastructure.audio_composer import (
    FFmpegAudioComposer,
)
from ai_film_studio.infrastructure.audio_composition_verifier import (
    FFmpegAudioCompositionVerifier,
)
from ai_film_studio.infrastructure.ffmpeg import FFmpegDiscovery
from ai_film_studio.infrastructure.ffprobe import FFprobeAdapter
from ai_film_studio.infrastructure.process_runner import ProcessRunner

RATE = 48000
SAMPLES_PER_FRAME = 2000
BLOCK = 1024


def file_hash(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def execute(runner, executable, arguments):

    result = runner.run(
        executable,
        arguments,
        timeout=120.0,
    )

    assert result.returncode == 0
    assert not result.stderr.strip()

    return result.stdout


def write_pcm(path, data):

    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(2)
        audio.setsampwidth(2)
        audio.setframerate(RATE)

        audio.writeframes(data)


def read_pcm(path, expected_samples):

    with wave.open(str(path), "rb") as audio:
        assert audio.getcomptype() == "NONE"
        assert audio.getframerate() == RATE
        assert audio.getnchannels() == 2
        assert audio.getsampwidth() == 2
        assert audio.getnframes() == expected_samples

        data = audio.readframes(expected_samples)

        assert len(data) == expected_samples * 4
        assert not audio.readframes(1)

    return data


def create_signal(samples, frequency):

    if frequency == 0:
        return bytes(samples * 4)

    data = bytearray()

    for index in range(samples):
        t = index / RATE

        left = int(10000 * math.sin(2 * math.pi * frequency * t))

        right = int(7000 * math.sin(2 * math.pi * (frequency + 137) * t))

        data.extend(struct.pack("<hh", left, right))

    return bytes(data)


def make_mkv(
    tools,
    runner,
    source,
    target,
    frames,
):

    execute(
        runner,
        tools.ffmpeg,
        [
            "-hide_banner",
            "-nostdin",
            "-v",
            "error",
            "-xerror",
            "-n",
            "-f",
            "lavfi",
            "-i",
            "color=c=blue:s=1920x1080:r=24",
            "-protocol_whitelist",
            "file",
            "-format_whitelist",
            "wav",
            "-i",
            str(source),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-frames:v",
            str(frames),
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "copy",
            "-sn",
            "-dn",
            "-f",
            "matroska",
            str(target),
        ],
    )


def encode_reference(
    tools,
    runner,
    source,
    target,
):

    execute(
        runner,
        tools.ffmpeg,
        [
            "-hide_banner",
            "-nostdin",
            "-v",
            "error",
            "-xerror",
            "-n",
            "-protocol_whitelist",
            "file",
            "-format_whitelist",
            "wav",
            "-i",
            str(source),
            "-map",
            "0:a:0",
            "-c:a",
            "aac",
            "-profile:a",
            "aac_low",
            "-b:a",
            "192k",
            "-vn",
            "-sn",
            "-dn",
            "-map_metadata",
            "-1",
            "-map_chapters",
            "-1",
            "-movie_timescale",
            "48000",
            "-use_editlist",
            "1",
            "-avoid_negative_ts",
            "disabled",
            "-movflags",
            "+faststart",
            "-f",
            "mp4",
            str(target),
        ],
    )


def decode_audio(
    tools,
    runner,
    source,
    target,
):

    execute(
        runner,
        tools.ffmpeg,
        [
            "-hide_banner",
            "-nostdin",
            "-v",
            "error",
            "-xerror",
            "-err_detect",
            "explode",
            "-n",
            "-protocol_whitelist",
            "file",
            "-format_whitelist",
            "mov",
            "-i",
            str(source),
            "-map",
            "0:a:0",
            "-c:a",
            "pcm_s16le",
            "-vn",
            "-sn",
            "-dn",
            "-f",
            "wav",
            str(target),
        ],
    )


def extract_source_pcm(
    tools,
    runner,
    source,
    target,
):

    execute(
        runner,
        tools.ffmpeg,
        [
            "-hide_banner",
            "-nostdin",
            "-v",
            "error",
            "-xerror",
            "-n",
            "-protocol_whitelist",
            "file",
            "-format_whitelist",
            "matroska",
            "-i",
            str(source),
            "-map",
            "0:a:0",
            "-c:a",
            "copy",
            "-vn",
            "-sn",
            "-dn",
            "-f",
            "wav",
            str(target),
        ],
    )


@pytest.fixture(scope="module")
def media(tmp_path_factory):

    root = tmp_path_factory.mktemp("audio composition sources").resolve()

    tools = FFmpegDiscovery().discover()
    runner = ProcessRunner()

    probe = FFprobeAdapter(
        tools.ffprobe,
        runner,
    )

    profile = OutputProfile()

    verifier = FFmpegAudioCompositionVerifier(
        tools.ffmpeg,
        tools.ffprobe,
        runner,
        probe,
    )

    composer = FFmpegAudioComposer(
        tools.ffmpeg,
        runner,
        probe,
        verifier,
    )

    definitions = {
        "single": (1, 431),
        "two": (2, 593),
        "fractional": (13, 719),
        "silence": (24, 0),
        "tone": (24, 887),
        "long": (48, 1031),
    }

    clips = {}
    signals = {}
    hashes = {}

    for name, (frames, frequency) in definitions.items():
        samples = frames * SAMPLES_PER_FRAME

        pcm = create_signal(
            samples,
            frequency,
        )

        wav_path = root / f"{name}.wav"
        mkv_path = root / f"{name}.mkv"

        write_pcm(wav_path, pcm)

        make_mkv(
            tools,
            runner,
            wav_path,
            mkv_path,
            frames,
        )

        extracted = root / f"{name}-extracted.wav"

        extract_source_pcm(
            tools,
            runner,
            mkv_path,
            extracted,
        )

        assert (
            read_pcm(
                extracted,
                samples,
            )
            == pcm
        )

        metadata = probe.inspect(
            mkv_path,
            count_frames=True,
        )

        assert metadata.video_streams[0].counted_frame_count == frames

        clips[name] = CompositionClip(
            mkv_path,
            frames,
        )

        signals[name] = pcm
        hashes[name] = file_hash(mkv_path)

    return {
        "tools": tools,
        "runner": runner,
        "probe": probe,
        "profile": profile,
        "composer": composer,
        "verifier": verifier,
        "clips": clips,
        "signals": signals,
        "hashes": hashes,
    }


def assert_cleanup(path):

    assert not list(path.glob(".audio-compose-*"))

    assert not list(path.glob(".audio-verify-*"))


def assert_sources_unchanged(media):

    for name, clip in media["clips"].items():
        assert file_hash(clip.path) == media["hashes"][name]


def inspect_timeline(
    media,
    path,
    expected_samples,
):

    raw = execute(
        media["runner"],
        media["tools"].ffprobe,
        [
            "-v",
            "error",
            "-protocol_whitelist",
            "file",
            "-format_whitelist",
            "mov",
            "-show_streams",
            "-show_packets",
            "-show_format",
            "-of",
            "json",
            "-i",
            str(path),
        ],
    )

    payload = json.loads(raw)

    assert len(payload["streams"]) == 1

    stream = payload["streams"][0]
    packets = payload["packets"]

    assert stream["codec_type"] == "audio"
    assert stream["codec_name"] == "aac"
    assert stream["profile"] == "LC"
    assert int(stream["sample_rate"]) == RATE
    assert int(stream["channels"]) == 2
    assert stream["channel_layout"] == "stereo"

    assert Fraction(stream["time_base"]) == Fraction(1, RATE)

    assert int(stream["start_pts"]) == 0

    assert int(stream["duration_ts"]) == expected_samples

    expected_padding = (-expected_samples) % BLOCK

    expected_packets = 1 + (expected_samples + BLOCK - 1) // BLOCK

    assert len(packets) == expected_packets

    skip_records = []
    padding_records = []

    total_duration = 0

    for index, packet in enumerate(packets):
        expected_pts = (index - 1) * BLOCK

        assert int(packet["pts"]) == expected_pts
        assert int(packet["dts"]) == expected_pts
        assert int(packet["duration"]) == BLOCK

        total_duration += int(packet["duration"])

        for record in packet.get("side_data_list", []):
            skip = int(record.get("skip_samples", 0))

            discard = int(record.get("discard_padding", 0))

            if skip:
                assert record["side_data_type"] == "Skip Samples"
                skip_records.append((index, skip))

            if discard:
                assert record["side_data_type"] == "Skip Samples"
                padding_records.append((index, discard))

    assert skip_records == [(0, BLOCK)]

    expected_records = [(expected_packets - 1, expected_padding)] if expected_padding else []

    assert padding_records == expected_records

    assert total_duration - BLOCK - expected_padding == expected_samples

    last = packets[-1]

    assert int(last["pts"]) + int(last["duration"]) - expected_padding == expected_samples


@pytest.mark.parametrize(
    "sequence",
    [
        ("single",),
        ("two",),
        ("fractional",),
        ("silence",),
        ("silence", "tone", "long"),
        ("long", "tone", "silence"),
        ("fractional",) * 3,
        ("single",) * 24,
        ("single", "two", "fractional") * 8,
        (
            "single",
            "two",
            "fractional",
            "silence",
            "tone",
            "long",
        ),
    ],
    ids=[
        "single-frame",
        "two-frames",
        "fractional-shot",
        "all-silence",
        "ordered",
        "reverse",
        "repeated",
        "single-frame-stress",
        "fractional-repetition",
        "mixed",
    ],
)
def test_real_audio_composition(
    media,
    tmp_path,
    sequence,
):

    target = tmp_path / "composed.mp4"

    clips = tuple(media["clips"][name] for name in sequence)

    frames = sum(clip.frame_count for clip in clips)

    samples = frames * SAMPLES_PER_FRAME

    result = media["composer"].compose(
        clips,
        target,
        profile=media["profile"],
    )

    assert result == target.resolve()
    assert target.is_file()
    assert target.stat().st_size > 0

    inspect_timeline(
        media,
        target,
        samples,
    )

    expected_pcm = b"".join(media["signals"][name] for name in sequence)

    assert len(expected_pcm) == samples * 4

    reference_wav = tmp_path / "reference.wav"
    reference_aac = tmp_path / "reference.mp4"

    write_pcm(
        reference_wav,
        expected_pcm,
    )

    encode_reference(
        media["tools"],
        media["runner"],
        reference_wav,
        reference_aac,
    )

    actual_decoded = tmp_path / "actual-decoded.wav"
    reference_decoded = tmp_path / "reference-decoded.wav"

    decode_audio(
        media["tools"],
        media["runner"],
        target,
        actual_decoded,
    )

    decode_audio(
        media["tools"],
        media["runner"],
        reference_aac,
        reference_decoded,
    )

    actual_pcm = read_pcm(
        actual_decoded,
        samples,
    )

    reference_pcm = read_pcm(
        reference_decoded,
        samples,
    )

    assert actual_pcm == reference_pcm

    if sequence == ("silence",):
        assert not any(actual_pcm)

    assert_sources_unchanged(media)
    assert_cleanup(tmp_path)


@pytest.mark.parametrize("delta", [-1, 1])
def test_wrong_expected_frame_count(
    media,
    tmp_path,
    delta,
):

    original = media["clips"]["fractional"]

    invalid = CompositionClip(
        original.path,
        original.frame_count + delta,
    )

    target = tmp_path / "invalid.mp4"

    with pytest.raises(MediaValidationError):
        media["composer"].compose(
            (invalid,),
            target,
            profile=media["profile"],
        )

    assert not target.exists()

    assert_sources_unchanged(media)
    assert_cleanup(tmp_path)


@pytest.mark.parametrize("delta", [-1, 1])
def test_wrong_source_pcm_sample_count(
    media,
    tmp_path,
    delta,
):

    frames = 13

    samples = frames * SAMPLES_PER_FRAME + delta

    source = tmp_path / "incorrect.wav"
    clip_path = tmp_path / "incorrect.mkv"

    write_pcm(
        source,
        create_signal(samples, 431),
    )

    make_mkv(
        media["tools"],
        media["runner"],
        source,
        clip_path,
        frames,
    )

    before = file_hash(clip_path)

    target = tmp_path / "invalid.mp4"

    clip = CompositionClip(
        clip_path,
        frames,
    )

    with pytest.raises(MediaValidationError):
        media["composer"].compose(
            (clip,),
            target,
            profile=media["profile"],
        )

    assert not target.exists()
    assert file_hash(clip_path) == before

    assert_cleanup(tmp_path)


def test_corrupt_source_rejected(media, tmp_path):

    source = tmp_path / "corrupt.mkv"

    source.write_bytes(b"invalid Matroska data")

    target = tmp_path / "invalid.mp4"

    with pytest.raises((MediaValidationError, RenderError)):
        media["composer"].compose(
            (CompositionClip(source, 1),),
            target,
            profile=media["profile"],
        )

    assert not target.exists()
    assert_cleanup(tmp_path)


def test_missing_source_rejected(media, tmp_path):

    source = tmp_path / "missing.mkv"
    target = tmp_path / "invalid.mp4"

    with pytest.raises(RenderError):
        media["composer"].compose(
            (CompositionClip(source, 1),),
            target,
            profile=media["profile"],
        )

    assert not target.exists()
    assert_cleanup(tmp_path)


def test_video_only_source_rejected(
    media,
    tmp_path,
):

    source = tmp_path / "video-only.mkv"

    execute(
        media["runner"],
        media["tools"].ffmpeg,
        [
            "-hide_banner",
            "-nostdin",
            "-v",
            "error",
            "-xerror",
            "-n",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=1920x1080:r=24",
            "-frames:v",
            "1",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-an",
            "-f",
            "matroska",
            str(source),
        ],
    )

    target = tmp_path / "invalid.mp4"

    with pytest.raises(MediaValidationError):
        media["composer"].compose(
            (CompositionClip(source, 1),),
            target,
            profile=media["profile"],
        )

    assert not target.exists()
    assert_cleanup(tmp_path)


def test_existing_destination_protected(
    media,
    tmp_path,
):

    target = tmp_path / "protected.mp4"

    target.write_bytes(b"protected existing media")

    before = file_hash(target)

    with pytest.raises(OutputExistsError):
        media["composer"].compose(
            (media["clips"]["single"],),
            target,
            profile=media["profile"],
        )

    assert file_hash(target) == before

    assert_cleanup(tmp_path)


def test_pre_cancelled_composition(
    media,
    tmp_path,
):

    target = tmp_path / "cancelled.mp4"

    event = Event()
    event.set()

    with pytest.raises(ProcessCancelledError):
        media["composer"].compose(
            (media["clips"]["long"],),
            target,
            profile=media["profile"],
            cancel_event=event,
        )

    assert not target.exists()

    assert_sources_unchanged(media)
    assert_cleanup(tmp_path)


def test_verifier_rejects_wrong_sample_budget(
    media,
    tmp_path,
):

    target = tmp_path / "valid.mp4"

    media["composer"].compose(
        (media["clips"]["single"],),
        target,
        profile=media["profile"],
    )

    before = file_hash(target)

    with pytest.raises(MediaValidationError):
        media["verifier"].verify(
            target,
            expected_samples=4000,
            profile=media["profile"],
        )

    assert file_hash(target) == before

    assert_cleanup(tmp_path)
