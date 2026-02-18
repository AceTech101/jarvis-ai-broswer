import logging
import ollama
from core.backends.base import AssistantBackend

log = logging.getLogger(__name__)


class OllamaBackend(AssistantBackend):
    """Local Ollama LLM backend with in-memory conversation history."""

    def __init__(self, config: dict):
        self.model = config.get("ollama_model", "llama3.1")
        self.memory_limit = config.get("conversation_memory_limit", 20)
        self._history: list[dict[str, str]] = []
        log.info("Ollama backend initialized (model: %s)", self.model)

    def ask(self, message: str, system_prompt: str) -> str:
        """Send message to Ollama and get response."""
        try:
            self._history.append({"role": "user", "content": message})

            # Trim history to memory limit
            if len(self._history) > self.memory_limit:
                self._history = self._history[-self.memory_limit:]

            messages = [
                {"role": "system", "content": system_prompt},
                *self._history,
            ]

            response = ollama.chat(model=self.model, messages=messages)
            reply = response["message"]["content"]

            self._history.append({"role": "assistant", "content": reply})
            return reply

        except ollama.ResponseError as e:
            log.error("Ollama error: %s", e)
            return "I apologize, Sir. The local model encountered an error."
        except Exception as e:
            log.error("Ollama connection error: %s", e)
            return "I apologize, Sir. I cannot reach the local model. Is Ollama running?"

    def clear_history(self) -> None:
        self._history.clear()

    def get_history(self) -> list[dict[str, str]]:
        return list(self._history)
