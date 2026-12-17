import unittest
from unittest.mock import Mock, patch

from focuspet.voice import VoiceCapture


class VoiceTests(unittest.TestCase):
    def setUp(self):
        self.capture = VoiceCapture(lambda: 10)
        self.process = Mock()
        self.capture.process = self.process

    def test_result_released_and_editable(self):
        self.process.poll.return_value = self.process.returncode = 0
        self.process.communicate.return_value = ("Встреча через час".encode(), None)
        self.assertEqual(self.capture.poll(), "Встреча через час")
        self.assertIsNone(self.capture.process)

    def test_cancel_discards_and_releases(self):
        self.process.poll.return_value = None
        self.capture.deadline = 11
        self.assertIsNone(self.capture.poll())
        self.capture.cancel()
        self.capture.cancel()
        self.process.kill.assert_called_once()
        self.process.communicate.assert_called_once()
        self.assertIsNone(self.capture.process)

    def test_timeout_and_permission_failure(self):
        self.process.poll.return_value = None
        with self.assertRaisesRegex(ValueError, "timed out"):
            self.capture.poll()
        self.process.kill.assert_called_once()
        self.capture.process = self.process
        self.process.poll.return_value = self.process.returncode = 1
        self.process.communicate.return_value = (b"", None)
        with self.assertRaisesRegex(ValueError, "microphone access"):
            self.capture.poll()
        self.assertIsNone(self.capture.process)

    def test_typed_fallback(self):
        with patch("focuspet.voice.os.name", "posix"):
            with self.assertRaisesRegex(ValueError, "type instead"):
                VoiceCapture().start()
