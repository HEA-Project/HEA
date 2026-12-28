"""Deterministic voice-turn state machine; contains no audio capture or playback."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import threading
import time
from collections import deque

from .types import SpeechInputError


class TurnState(str, Enum):
    IDLE = "IDLE"
    LISTENING = "LISTENING"
    PROCESSING = "PROCESSING"
    OUTPUT_READY = "OUTPUT_READY"
    SPEAKING = "SPEAKING"
    INTERRUPTED = "INTERRUPTED"


class TurnReason(str, Enum):
    SESSION_STARTED = "session_started"
    UTTERANCE_READY = "utterance_ready"
    RESPONSE_READY = "response_ready"
    OUTPUT_RENDERED = "output_rendered"
    PLAYBACK_STARTED = "playback_started"
    PLAYBACK_FINISHED = "playback_finished"
    USER_BARGE_IN = "user_barge_in"
    CANCELLED = "cancelled"
    RETRY_REQUESTED = "retry_requested"


@dataclass(frozen=True, slots=True)
class TurnTransition:
    sequence: int
    previous: TurnState
    current: TurnState
    reason: TurnReason
    monotonic_ns: int


_ALLOWED: dict[tuple[TurnState, TurnState], TurnReason] = {
    (TurnState.IDLE, TurnState.LISTENING): TurnReason.SESSION_STARTED,
    (TurnState.LISTENING, TurnState.PROCESSING): TurnReason.UTTERANCE_READY,
    (TurnState.LISTENING, TurnState.IDLE): TurnReason.CANCELLED,
    (TurnState.PROCESSING, TurnState.SPEAKING): TurnReason.RESPONSE_READY,
    (TurnState.PROCESSING, TurnState.OUTPUT_READY): TurnReason.OUTPUT_RENDERED,
    (TurnState.OUTPUT_READY, TurnState.SPEAKING): TurnReason.PLAYBACK_STARTED,
    (TurnState.OUTPUT_READY, TurnState.IDLE): TurnReason.CANCELLED,
    (TurnState.PROCESSING, TurnState.LISTENING): TurnReason.RETRY_REQUESTED,
    (TurnState.PROCESSING, TurnState.IDLE): TurnReason.CANCELLED,
    (TurnState.SPEAKING, TurnState.IDLE): TurnReason.PLAYBACK_FINISHED,
    (TurnState.SPEAKING, TurnState.INTERRUPTED): TurnReason.USER_BARGE_IN,
    (TurnState.INTERRUPTED, TurnState.LISTENING): TurnReason.SESSION_STARTED,
    (TurnState.INTERRUPTED, TurnState.IDLE): TurnReason.CANCELLED,
}


class TurnController:
    """Thread-safe turn-state machine with explicit, auditable transitions."""

    def __init__(self) -> None:
        self._state = TurnState.IDLE
        self._sequence = 0
        self._lock = threading.RLock()
        self._history: deque[TurnTransition] = deque(maxlen=256)

    @property
    def state(self) -> TurnState:
        with self._lock:
            return self._state

    @property
    def output_cancel_required(self) -> bool:
        """True while a response is interrupted; the external player must stop output."""
        return self.state is TurnState.INTERRUPTED

    @property
    def sequence(self) -> int:
        with self._lock:
            return self._sequence

    def history(self) -> tuple[TurnTransition, ...]:
        with self._lock:
            return tuple(self._history)

    def transition(self, target: TurnState, reason: TurnReason) -> TurnTransition:
        if not isinstance(target, TurnState):
            raise SpeechInputError("target must be a TurnState")
        if not isinstance(reason, TurnReason):
            raise SpeechInputError("reason must be a TurnReason")
        with self._lock:
            expected = _ALLOWED.get((self._state, target))
            if expected is None or expected is not reason:
                raise SpeechInputError(
                    f"invalid turn transition {self._state.value} -> {target.value} for reason {reason.value}"
                )
            previous = self._state
            self._sequence += 1
            item = TurnTransition(
                sequence=self._sequence,
                previous=previous,
                current=target,
                reason=reason,
                monotonic_ns=time.monotonic_ns(),
            )
            self._state = target
            self._history.append(item)
            return item

    def start_listening(self) -> TurnTransition:
        return self.transition(TurnState.LISTENING, TurnReason.SESSION_STARTED)

    def utterance_ready(self) -> TurnTransition:
        return self.transition(TurnState.PROCESSING, TurnReason.UTTERANCE_READY)

    def response_ready(self) -> TurnTransition:
        return self.transition(TurnState.SPEAKING, TurnReason.RESPONSE_READY)

    def output_rendered(self) -> TurnTransition:
        return self.transition(TurnState.OUTPUT_READY, TurnReason.OUTPUT_RENDERED)

    def playback_started(self) -> TurnTransition:
        return self.transition(TurnState.SPEAKING, TurnReason.PLAYBACK_STARTED)

    def playback_finished(self) -> TurnTransition:
        return self.transition(TurnState.IDLE, TurnReason.PLAYBACK_FINISHED)

    def user_barge_in(self) -> TurnTransition:
        return self.transition(TurnState.INTERRUPTED, TurnReason.USER_BARGE_IN)

    def resume_listening(self) -> TurnTransition:
        return self.transition(TurnState.LISTENING, TurnReason.SESSION_STARTED)

    def retry_listening(self) -> TurnTransition:
        return self.transition(TurnState.LISTENING, TurnReason.RETRY_REQUESTED)

    def cancel(self) -> TurnTransition:
        return self.transition(TurnState.IDLE, TurnReason.CANCELLED)
