from core.backends.base import AssistantBackend


def create_assistant(backend_type: str, config: dict) -> AssistantBackend:
    """Factory: create the appropriate LLM backend."""
    if backend_type == "openai":
        from core.backends.openai_backend import OpenAIBackend
        return OpenAIBackend(config)
    elif backend_type == "local":
        from core.backends.ollama_backend import OllamaBackend
        return OllamaBackend(config)
    else:
        raise ValueError(
            f"Unknown backend '{backend_type}'. Use 'openai' or 'local'."
        )
