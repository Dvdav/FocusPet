import io
import unittest
from unittest.mock import patch
import wave

from focuspet.sound import cue_audio, play_cue


class CueTests(unittest.TestCase):
    def test_silent_opt_out(self):
        with patch("focuspet.sound.threading.Thread") as thread:
            play_cue(0)
            thread.assert_not_called()

    def test_volume_and_wave_format(self):
        with wave.open(io.BytesIO(cue_audio(25))) as audio:
            self.assertEqual(audio.getframerate(), 8000)
            self.assertEqual(audio.getnframes(), 1200)
            self.assertLessEqual(max(audio.readframes(1200)), 138)
        with self.assertRaises(ValueError):
            cue_audio(101)
