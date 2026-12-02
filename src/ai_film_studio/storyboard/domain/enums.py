"""Shared storyboard contract vocabulary."""

from enum import StrEnum

from ai_film_studio.domain.enums import CameraMotion as CameraMotion


class SpeechKind(StrEnum):
    DIALOGUE = "dialogue"
    NARRATION = "narration"


class SpeechSource(StrEnum):
    LIVE_CHARACTER = "live_character"
    OFFSCREEN_CHARACTER = "offscreen_character"
    SCREEN_VOICE = "screen_voice"
    RADIO_VOICE = "radio_voice"
    VOICEOVER = "voiceover"


class StoryPhase(StrEnum):
    BEGINNING = "beginning"
    DEVELOPMENT = "development"
    CLIMAX = "climax"
    RESOLUTION = "resolution"
    CLIFFHANGER = "cliffhanger"


class RevisionOrigin(StrEnum):
    GENERATED = "generated"
    MANUALLY_EDITED = "manually_edited"
    SELECTIVELY_REGENERATED = "selectively_regenerated"


class AttemptOutcome(StrEnum):
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    TRANSPORT_FAILURE = "transport_failure"
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"
    PROTOCOL_FAILURE = "protocol_failure"
    RESPONSE_TOO_LARGE = "response_too_large"


class StageKind(StrEnum):
    EPISODE_BRIEF = "episode_brief"
    STORY_OUTLINE = "story_outline"
    SCENE_ALLOCATION = "scene_allocation"
    SCREENPLAY_GROUP = "screenplay_group"
    SCREENPLAY = "screenplay"
    SHOT_PLAN = "shot_plan"
    VISUAL_ENRICHMENT = "visual_enrichment"
    CREATIVE_STORYBOARD = "creative_storyboard"


class JobStatus(StrEnum):
    PENDING = "pending"
    VALIDATING = "validating"
    GENERATING = "generating"
    ASSEMBLING = "assembling"
    VERIFYING = "verifying"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    RESOURCE_BLOCKED = "resource_blocked"


class ResourceState(StrEnum):
    NOT_ACQUIRED = "not_acquired"
    OWNED = "owned"
    RELEASED = "released"
    UNCERTAIN = "uncertain"


class ResourceSessionStatus(StrEnum):
    ACTIVE = "active"
    REQUEST_IN_FLIGHT = "request_in_flight"
    CLEANING_UP = "cleaning_up"
    RELEASED = "released"
    UNCERTAIN = "uncertain"


class RecoveryOutcome(StrEnum):
    RESOLVED = "resolved"
    REJECTED = "rejected"
