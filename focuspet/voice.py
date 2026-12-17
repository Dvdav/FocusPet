"""One local Windows speech utterance, started and cancelled by the caller."""
import os
from pathlib import Path
import subprocess
import time


_SCRIPT = """
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$engine = New-Object System.Speech.Recognition.SpeechRecognitionEngine
try {
    $engine.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar))
    $engine.SetInputToDefaultAudioDevice()
    $result = $engine.Recognize([TimeSpan]::FromSeconds(5))
    if ($null -ne $result) {
        [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
        [Console]::Write($result.Text.Substring(0, [Math]::Min(512, $result.Text.Length)))
    }
} finally {
    $engine.Dispose()
}
"""


class VoiceCapture:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.process = None
        self.deadline = 0.0

    def start(self) -> None:
        if self.process is not None:
            raise ValueError("Dictation is already active.")
        if os.name != "nt":
            raise ValueError("Local dictation requires a Windows speech recognizer. You can type instead.")
        executable = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        self.process = subprocess.Popen(
            [str(executable), "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", _SCRIPT],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW)
        self.deadline = self.clock() + 15

    def cancel(self) -> None:
        process = self.process
        if process is not None:
            if process.poll() is None:
                process.kill()
            process.communicate()
            self.process = None

    def poll(self) -> str | None:
        process = self.process
        if process is None:
            raise ValueError("Dictation is inactive.")
        if process.poll() is None:
            if self.clock() < self.deadline:
                return None
            self.cancel()
            raise ValueError("Dictation timed out. Try again or type your reminder.")
        output, _ = process.communicate()
        self.process = None
        if process.returncode:
            raise ValueError("Local dictation unavailable. Check the installed speech language and microphone access.")
        text = output.decode("utf-8-sig").strip()
        if not text:
            raise ValueError("No speech recognized. Try again or type your reminder.")
        return text
