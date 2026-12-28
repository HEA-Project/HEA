"""Voice-turn state-machine tests; no microphone or playback dependency."""

from __future__ import annotations

import unittest

from hea.speech import SpeechInputError, TurnController, TurnReason, TurnState


class TurnControllerTests(unittest.TestCase):
    def setUp(self):
        self.turns = TurnController()

    def test_state_machine_happy_path(self):
        self.assertEqual(self.turns.state, TurnState.IDLE)
        self.turns.start_listening()
        self.turns.utterance_ready()
        self.turns.response_ready()
        self.turns.playback_finished()
        self.assertEqual(self.turns.state, TurnState.IDLE)
        self.assertEqual(self.turns.sequence, 4)

    def test_user_barge_in_marks_output_cancel_required(self):
        self.turns.start_listening()
        self.turns.utterance_ready()
        self.turns.response_ready()
        transition = self.turns.user_barge_in()
        self.assertEqual(transition.current, TurnState.INTERRUPTED)
        self.assertTrue(self.turns.output_cancel_required)

    def test_resume_after_interruption(self):
        self.turns.start_listening()
        self.turns.utterance_ready()
        self.turns.response_ready()
        self.turns.user_barge_in()
        self.turns.resume_listening()
        self.assertEqual(self.turns.state, TurnState.LISTENING)
        self.assertFalse(self.turns.output_cancel_required)

    def test_retry_from_processing(self):
        self.turns.start_listening()
        self.turns.utterance_ready()
        self.turns.retry_listening()
        self.assertEqual(self.turns.state, TurnState.LISTENING)

    def test_cancel_from_listening(self):
        self.turns.start_listening()
        self.turns.cancel()
        self.assertEqual(self.turns.state, TurnState.IDLE)

    def test_cancel_from_processing(self):
        self.turns.start_listening()
        self.turns.utterance_ready()
        self.turns.cancel()
        self.assertEqual(self.turns.state, TurnState.IDLE)

    def test_cancel_from_interrupted(self):
        self.turns.start_listening()
        self.turns.utterance_ready()
        self.turns.response_ready()
        self.turns.user_barge_in()
        self.turns.cancel()
        self.assertEqual(self.turns.state, TurnState.IDLE)

    def test_rejects_skipped_states(self):
        with self.assertRaises(SpeechInputError):
            self.turns.response_ready()

    def test_rejects_wrong_reason_for_transition(self):
        with self.assertRaises(SpeechInputError):
            self.turns.transition(TurnState.LISTENING, TurnReason.CANCELLED)

    def test_rejects_non_enum_values(self):
        with self.assertRaises(SpeechInputError):
            self.turns.transition("LISTENING", TurnReason.SESSION_STARTED)

    def test_history_is_bounded(self):
        for _ in range(200):
            self.turns.start_listening()
            self.turns.cancel()
        history = self.turns.history()
        self.assertEqual(len(history), 256)
        self.assertEqual(history[-1].sequence, 400)

    def test_history_returns_immutable_snapshot(self):
        self.turns.start_listening()
        history = self.turns.history()
        self.turns.cancel()
        self.assertEqual(len(history), 1)
        self.assertEqual(self.turns.sequence, 2)


if __name__ == "__main__":
    unittest.main()
