import os
import time
import tempfile
import logging
from openai import OpenAI
from pygame import mixer

log = logging.getLogger(__name__)


class SpeechEngine:
    """Text-to-speech using OpenAI TTS + pygame playback."""

    def __init__(self, config: dict):
        self.client = OpenAI(api_key=config["openai_api_key"])
        self.voice = config.get("openai_tts_voice", "echo")
        mixer.init()
        log.info("Speech engine initialized (voice: %s)", self.voice)

    def speak(self, text: str) -> None:
        """Generate speech from text and play it."""
        if not text or not text.strip():
            return

        try:
            speech_file = self._generate(text)
            self._play(speech_file)
        except Exception as e:
            log.error("TTS error: %s", e)

    def _generate(self, text: str) -> str:
        """Generate TTS audio file, return path."""
        fd, path = tempfile.mkstemp(suffix=".mp3")
        os.close(fd)

        response = self.client.audio.speech.create(
            model="tts-1", voice=self.voice, input=text
        )
        response.stream_to_file(path)
        return path

    def _play(self, file_path: str) -> None:
        """Play audio file and clean up."""
        try:
            mixer.music.load(file_path)
            mixer.music.play()
            while mixer.music.get_busy():
                time.sleep(0.1)
            mixer.music.unload()
        finally:
            try:
                os.remove(file_path)
            except OSError:
                pass

    def cleanup(self) -> None:
        """Clean up mixer resources."""
        try:
            mixer.music.stop()
            mixer.quit()
        except Exception:
            pass
