from abc import ABC, abstractmethod


class AssistantBackend(ABC):
    """Abstract base class for LLM backends."""

    @abstractmethod
    def ask(self, message: str, system_prompt: str) -> str:
        """Send a message and get a response."""

    @abstractmethod
    def clear_history(self) -> None:
        """Clear conversation history."""

    @abstractmethod
    def get_history(self) -> list[dict[str, str]]:
        """Return conversation history."""
