"""Short, optional local cue for Windows quick reminders."""
import io
import math
import os
import threading
import wave


def cue_audio(volume: int) -> bytes:
    if type(volume) is not int or not 0 <= volume <= 100:
        raise ValueError("Choose a volume from 0 to 100.")
    output = io.BytesIO()
    with wave.open(output, "wb") as stream:
        stream.setparams((1, 1, 8000, 0, "NONE", ""))
        samples = bytes(round(128 + volume * 0.4 * math.sin(i * 2 * math.pi * 440 / 8000)
                              * min(1, i / 160, (1199 - i) / 320)) for i in range(1200))
        stream.writeframes(samples)
    return output.getvalue()


def play_cue(volume: int) -> None:
    if not volume or os.name != "nt":
        return

    def play():
        try:
            import winsound
            winsound.PlaySound(cue_audio(volume), winsound.SND_MEMORY | winsound.SND_SYNC)
        except (ImportError, OSError, RuntimeError):
            pass  # The visual reminder remains available.
    threading.Thread(target=play, daemon=True).start()
