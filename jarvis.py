import sys
import signal
import time
import logging
from RealtimeSTT import AudioToTextRecorder
from config import load_config
from core.assistant import create_assistant
from core.speech import SpeechEngine
from core.prompts import JARVIS_SYSTEM_PROMPT
from devices.registry import DeviceRegistry


class JarvisAssistant:
    """Main Jarvis voice assistant."""

    def __init__(self):
        self.config = load_config()
        self._setup_logging()
        self.running = False
        self.skip_wake_word = False

        log = logging.getLogger(__name__)

        # Initialize components
        backend = self.config["jarvis_backend"]
        log.info("Starting Jarvis with '%s' backend...", backend)

        self.assistant = create_assistant(backend, self.config)
        self.speech = SpeechEngine(self.config)
        self.devices = DeviceRegistry(self.config)
        self.recorder = AudioToTextRecorder(
            spinner=False,
            model=self.config.get("whisper_model", "tiny.en"),
            language="en",
            post_speech_silence_duration=self.config.get("speech_silence_duration", 0.1),
            silero_sensitivity=self.config.get("silero_sensitivity", 0.4),
        )

        log.info("Jarvis initialized successfully.")

    def run(self):
        """Main listening loop."""
        self.running = True
        signal.signal(signal.SIGINT, self._shutdown)

        wake_word = self.config["wake_word"].lower()
        print(f"\nJarvis is ready. Say '{wake_word}' to activate...\n")

        while self.running:
            try:
                text = self.recorder.text()
                if not text:
                    continue

                if wake_word in text.lower() or self.skip_wake_word:
                    self._handle(text)

            except Exception as e:
                logging.getLogger(__name__).error("Loop error: %s", e)
                if self.config.get("debug_mode"):
                    raise

    def _handle(self, text: str):
        """Process a user command."""
        print(f"  You: {text}")
        self.recorder.stop()

        try:
            # Add timestamp for context
            message = f"{text} [{time.strftime('%Y-%m-%d %H:%M:%S')}]"

            # Get response from LLM
            response = self.assistant.ask(message, JARVIS_SYSTEM_PROMPT)
            spoken, tag = self._split_response(response)
            print(f"  Jarvis: {spoken}")

            # Speak the response
            self.speech.speak(spoken)

            # Execute device command if present
            if tag:
                status = self.devices.parse_and_execute(tag)
                logging.getLogger(__name__).info("Device: %s -> %s", tag, status.value)

            # Stay in conversation mode if Jarvis asked a question
            self.skip_wake_word = "?" in response

        except Exception as e:
            logging.getLogger(__name__).error("Handle error: %s", e)
            self.speech.speak("I apologize, Sir. I encountered an error.")

        finally:
            self.recorder.start()

    @staticmethod
    def _split_response(response: str) -> tuple[str, str | None]:
        """Split response into spoken text and optional command tag."""
        if "#" in response:
            parts = response.rsplit("#", 1)
            return parts[0].strip(), f"#{parts[1].strip()}"
        return response, None

    def _shutdown(self, signum=None, frame=None):
        """Graceful shutdown."""
        print("\n  Shutting down Jarvis...")
        self.running = False
        try:
            self.recorder.stop()
        except Exception:
            pass
        self.speech.cleanup()
        sys.exit(0)

    def _setup_logging(self):
        level = getattr(logging, self.config.get("log_level", "INFO"))
        logging.basicConfig(
            level=level,
            format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            datefmt="%H:%M:%S",
        )


if __name__ == "__main__":
    jarvis = JarvisAssistant()
    jarvis.run()
