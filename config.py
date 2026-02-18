import os
from pathlib import Path
from dotenv import load_dotenv


def load_config() -> dict:
    """Load configuration from .env file."""
    env_path = Path(__file__).parent / ".env"
    if not env_path.exists():
        raise FileNotFoundError(
            f".env file not found at {env_path}\n"
            "Copy .env.example to .env and fill in your settings."
        )

    load_dotenv(env_path)

    return {
        # Backend
        "jarvis_backend": os.getenv("JARVIS_BACKEND", "local"),
        # OpenAI
        "openai_api_key": os.getenv("OPENAI_API_KEY", ""),
        "openai_assistant_id": os.getenv("OPENAI_ASSISTANT_ID", ""),
        "openai_thread_id": os.getenv("OPENAI_THREAD_ID", ""),
        "openai_model": os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        "openai_tts_voice": os.getenv("OPENAI_TTS_VOICE", "echo"),
        # Ollama
        "ollama_model": os.getenv("OLLAMA_MODEL", "llama3.1"),
        "ollama_host": os.getenv("OLLAMA_HOST", "http://localhost:11434"),
        # Voice
        "wake_word": os.getenv("WAKE_WORD", "jarvis"),
        "whisper_model": os.getenv("WHISPER_MODEL", "tiny.en"),
        "speech_silence_duration": float(os.getenv("SPEECH_SILENCE_DURATION", "0.1")),
        "silero_sensitivity": float(os.getenv("SILERO_SENSITIVITY", "0.4")),
        "conversation_memory_limit": int(os.getenv("CONVERSATION_MEMORY_LIMIT", "20")),
        # Devices
        "devices_enabled": os.getenv("DEVICES_ENABLED", "true").lower() == "true",
        "printer_type": os.getenv("PRINTER_TYPE", "mock"),
        "printer_endpoint": os.getenv("PRINTER_ENDPOINT", ""),
        "printer_api_key": os.getenv("PRINTER_API_KEY", ""),
        "lights_type": os.getenv("LIGHTS_TYPE", "mock"),
        "lights_endpoint": os.getenv("LIGHTS_ENDPOINT", ""),
        "lights_api_key": os.getenv("LIGHTS_API_KEY", ""),
        # Spotify
        "spotify_client_id": os.getenv("SPOTIFY_CLIENT_ID", ""),
        "spotify_client_secret": os.getenv("SPOTIFY_CLIENT_SECRET", ""),
        # Browser Agent (extension-based)
        "browser_agent_max_steps": int(os.getenv("BROWSER_AGENT_MAX_STEPS", "15")),
        "browser_agent_timeout": int(os.getenv("BROWSER_AGENT_TIMEOUT", "300")),
        # Playwright Agent (autonomous browser)
        "playwright_headless": os.getenv("PLAYWRIGHT_HEADLESS", "false").lower() == "true",
        "playwright_user_data_dir": os.getenv("PLAYWRIGHT_USER_DATA_DIR", str(Path(__file__).parent / "data" / "browser_profile")),
        "playwright_model": os.getenv("PLAYWRIGHT_AGENT_MODEL", "gpt-4o"),
        "playwright_max_steps": int(os.getenv("PLAYWRIGHT_MAX_STEPS", "20")),
        # Debug
        "debug_mode": os.getenv("DEBUG_MODE", "false").lower() == "true",
        "log_level": os.getenv("LOG_LEVEL", "INFO"),
    }
