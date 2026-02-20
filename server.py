"""Jarvis Web Dashboard - Flask + SocketIO server."""

import base64
import io
import json
import time
import uuid
import logging
import urllib.request
from pathlib import Path
from urllib.parse import urlparse
from flask import Flask, render_template, request, jsonify, Response
from flask_socketio import SocketIO, emit
from openai import OpenAI
from config import load_config
from core.assistant import create_assistant
from core.prompts import JARVIS_SYSTEM_PROMPT
from core.memory import JarvisMemory
from core.browser_agent import BrowserAgent
from core.playwright_agent import JarvisPlaywrightAgent
from devices.registry import DeviceRegistry

# Setup
config = load_config()
logging.basicConfig(
    level=getattr(logging, config.get("log_level", "INFO")),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

app = Flask(__name__, template_folder="web", static_folder="web", static_url_path="/static")
app.config["SECRET_KEY"] = "jarvis-secret"
socketio = SocketIO(app, cors_allowed_origins="*")

# CORS for Chrome extension (permissive for browser/* since server is localhost-only)
@app.after_request
def add_cors_headers(response):
    origin = request.headers.get("Origin", "")
    if request.path.startswith("/api/browser") or origin.startswith("chrome-extension://") or "localhost" in origin:
        response.headers["Access-Control-Allow-Origin"] = origin or "*"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    return response

# Browser agent sessions
_browser_agents: dict[str, BrowserAgent] = {}
_playwright_agents: dict[str, JarvisPlaywrightAgent] = {}
_playwright_tasks: dict[str, dict] = {}  # session_id -> {task, result, status}

# Components
assistant = create_assistant(config["jarvis_backend"], config)
devices = DeviceRegistry(config)
tts_client = OpenAI(api_key=config["openai_api_key"])
tts_voice = config.get("openai_tts_voice", "echo")
START_TIME = time.time()

# Memory + Tools
DATA_DIR = str(Path(__file__).parent / "data")
WORKSPACE_DIR = str(Path(__file__).parent / "workspace")
memory = JarvisMemory(DATA_DIR, openai_client=tts_client)

if hasattr(assistant, "set_tool_context"):
    assistant.set_tool_context({
        "openai_client": tts_client,
        "memory": memory,
        "workspace_dir": WORKSPACE_DIR,
        "spotify_client_id": config.get("spotify_client_id", ""),
        "spotify_client_secret": config.get("spotify_client_secret", ""),
        "playwright_model": config.get("playwright_model", "gpt-4o"),
        "playwright_headless": config.get("playwright_headless", False),
        "playwright_user_data_dir": config.get("playwright_user_data_dir", ""),
    })

# --- Weather Cache ---
_weather_cache = {"data": None, "timestamp": 0}
WEATHER_CACHE_TTL = 600  # 10 minutes


def get_weather():
    """Fetch weather from wttr.in with 10-minute cache."""
    now = time.time()
    if _weather_cache["data"] and (now - _weather_cache["timestamp"]) < WEATHER_CACHE_TTL:
        return _weather_cache["data"]

    try:
        url = "https://wttr.in/?format=j1"
        req = urllib.request.Request(url, headers={"User-Agent": "Jarvis/1.0"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            raw = json.loads(resp.read().decode())
        current = raw["current_condition"][0]
        weather = {
            "temp_f": current["temp_F"],
            "temp_c": current["temp_C"],
            "condition": current["weatherDesc"][0]["value"],
            "humidity": current["humidity"],
            "wind_mph": current["windspeedMiles"],
            "feels_like_f": current["FeelsLikeF"],
            "area": raw.get("nearest_area", [{}])[0].get("areaName", [{}])[0].get("value", ""),
        }
        _weather_cache["data"] = weather
        _weather_cache["timestamp"] = now
        return weather
    except Exception as e:
        log.warning("Weather fetch failed: %s", e)
        return _weather_cache["data"] or {"temp_f": "--", "condition": "Unavailable", "area": ""}


# --- Conversation Persistence ---
HISTORY_FILE = Path(__file__).parent / "data" / "history.json"


def save_message(role, text, command=None):
    """Append a message to persistent history."""
    HISTORY_FILE.parent.mkdir(exist_ok=True)
    history = load_history()
    history.append({
        "role": role,
        "text": text,
        "command": command,
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
    })
    # Keep last 50 messages
    history = history[-50:]
    HISTORY_FILE.write_text(json.dumps(history, indent=2))


def load_history():
    """Load conversation history from file."""
    if HISTORY_FILE.exists():
        try:
            return json.loads(HISTORY_FILE.read_text())
        except (json.JSONDecodeError, OSError):
            return []
    return []


def split_response(response: str) -> tuple[str, str | None]:
    """Split response into spoken text and optional command tag."""
    if "#" in response:
        parts = response.rsplit("#", 1)
        return parts[0].strip(), f"#{parts[1].strip()}"
    return response, None


# --- Routes ---

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/config", methods=["GET"])
def get_config():
    """Return safe config for frontend."""
    return jsonify({
        "backend": config["jarvis_backend"],
        "model": config.get("openai_model", config.get("ollama_model", "unknown")),
        "wake_word": config["wake_word"],
        "tts_voice": config.get("openai_tts_voice", "echo"),
        "devices_enabled": config.get("devices_enabled", False),
        "devices": list(devices.devices.keys()),
    })


@app.route("/api/status", methods=["GET"])
def get_status():
    """Return live dashboard status data."""
    uptime_seconds = int(time.time() - START_TIME)
    hours, remainder = divmod(uptime_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)

    weather = get_weather()
    return jsonify({
        "time": time.strftime("%H:%M:%S"),
        "date": time.strftime("%A, %B %d, %Y"),
        "uptime": f"{hours}h {minutes}m {seconds}s",
        "backend": config["jarvis_backend"],
        "model": config.get("openai_model", config.get("ollama_model", "unknown")),
        "weather": weather,
        "devices_online": len(devices.devices),
    })


@app.route("/api/devices", methods=["GET"])
def get_devices():
    """List all devices and their supported commands."""
    result = {}
    for dev_id, device in devices.devices.items():
        result[dev_id] = {
            "name": device.name,
            "commands": device.get_supported_commands(),
        }
    return jsonify(result)


@app.route("/api/devices/<device_id>/<command>", methods=["POST"])
def control_device(device_id, command):
    """Execute a device command directly."""
    args = request.json.get("args", []) if request.json else []
    status = devices.execute(device_id, command, args)
    return jsonify({"device": device_id, "command": command, "status": status.value})


@app.route("/api/tts", methods=["POST"])
def text_to_speech():
    """Generate TTS audio from text using OpenAI."""
    text = request.json.get("text", "").strip() if request.json else ""
    if not text:
        return jsonify({"error": "No text provided"}), 400

    try:
        response = tts_client.audio.speech.create(
            model="tts-1", voice=tts_voice, input=text,
            response_format="opus", speed=1.0
        )
        audio_data = io.BytesIO()
        for chunk in response.iter_bytes():
            audio_data.write(chunk)
        audio_data.seek(0)
        return Response(audio_data.read(), mimetype="audio/ogg")
    except Exception as e:
        log.error("TTS error: %s", e)
        return jsonify({"error": "TTS failed"}), 500


# --- WebSocket Events ---

@socketio.on("connect")
def handle_connect():
    log.info("Client connected: %s", request.sid)
    emit("status", {"message": "Connected to Jarvis", "backend": config["jarvis_backend"]})
    # Send conversation history
    history = load_history()
    if history:
        emit("load_history", {"messages": history})


@socketio.on("disconnect")
def handle_disconnect():
    log.info("Client disconnected: %s", request.sid)


@socketio.on("chat")
def handle_chat(data):
    """Process a chat message - stream tokens to client in real time."""
    message = data.get("message", "").strip()
    if not message:
        return

    log.info("User: %s", message)
    save_message("user", message)
    emit("typing", {"status": True})

    # Track topic for interaction patterns
    memory.track_topic(message)

    # Build prompt with memory context
    now = time.strftime('%A, %B %d, %Y at %I:%M %p')
    context = memory.get_context_summary()
    prompt_with_context = JARVIS_SYSTEM_PROMPT
    if context:
        prompt_with_context = JARVIS_SYSTEM_PROMPT + "\n\n" + context

    message_with_time = f"[Current date/time: {now}] {message}"

    try:
        if hasattr(assistant, "stream_ask"):
            full_text = ""
            emit("stream_start", {})
            for token in assistant.stream_ask(message_with_time, prompt_with_context):
                full_text += token
                emit("stream_token", {"token": token})
            emit("typing", {"status": False})

            spoken, tag = split_response(full_text)
            result = {"text": spoken, "command": None}

            if tag:
                dev_id, cmd, args = DeviceRegistry.parse_tag(tag)
                status = devices.execute(dev_id, cmd, args)
                result["command"] = {"device": dev_id, "action": cmd, "args": args, "status": status.value}
                log.info("Device: %s -> %s", tag, status.value)

            save_message("jarvis", spoken, result.get("command"))
            emit("stream_end", result)
        else:
            response = assistant.ask(message_with_time, prompt_with_context)
            spoken, tag = split_response(response)
            result = {"text": spoken, "command": None}

            if tag:
                dev_id, cmd, args = DeviceRegistry.parse_tag(tag)
                status = devices.execute(dev_id, cmd, args)
                result["command"] = {"device": dev_id, "action": cmd, "args": args, "status": status.value}

            save_message("jarvis", spoken, result.get("command"))
            emit("typing", {"status": False})
            emit("response", result)

    except Exception as e:
        log.error("Chat error: %s", e)
        emit("typing", {"status": False})
        emit("response", {"text": "I apologize, Sir. I encountered an error.", "command": None})


@socketio.on("feedback")
def handle_feedback(data):
    """Save user feedback on a Jarvis response."""
    message_snippet = data.get("text", "")
    rating = data.get("rating", "")
    if message_snippet and rating in ("up", "down"):
        memory.save_feedback(message_snippet, rating)
        log.info("Feedback: %s on '%s...'", rating, message_snippet[:50])


@socketio.on("clear_history")
def handle_clear():
    assistant.clear_history()
    if HISTORY_FILE.exists():
        HISTORY_FILE.write_text("[]")
    emit("status", {"message": "Conversation history cleared"})


# --- Browser Extension Endpoints ---

@app.route("/api/browser/ask", methods=["POST", "OPTIONS"])
def browser_ask():
    """Copilot mode: ask Jarvis about the current page."""
    if request.method == "OPTIONS":
        return "", 204
    data = request.json or {}
    message = data.get("message", "").strip()
    page_context = data.get("page_context", {})
    model_override = data.get("model", "")
    attachments = data.get("attachments", [])

    if not message:
        return jsonify({"error": "No message provided"}), 400

    # Build source metadata from page context
    url = page_context.get("url", "")
    title = page_context.get("title", "")
    text = (page_context.get("visibleText", "") or "")[:3000]
    sources = []
    if url and not url.startswith("chrome"):
        domain = urlparse(url).netloc or ""
        sources.append({
            "url": url,
            "title": title or domain,
            "domain": domain,
            "favicon": f"https://www.google.com/s2/favicons?domain={domain}&sz=32",
        })

    # Build page-aware prompt
    augmented_message = f"""[Browser Context]
URL: {url}
Title: {title}
Page content (truncated): {text}

User question: {message}"""

    now = time.strftime('%A, %B %d, %Y at %I:%M %p')
    context = memory.get_context_summary()
    prompt = JARVIS_SYSTEM_PROMPT
    if context:
        prompt += "\n\n" + context

    augmented_message = f"[Current date/time: {now}] {augmented_message}"

    try:
        # Handle image attachments (vision)
        if attachments and any(a.get("type") == "image" for a in attachments):
            img_att = next(a for a in attachments if a.get("type") == "image")
            content_parts = [
                {"type": "text", "text": augmented_message},
                {"type": "image_url", "image_url": {
                    "url": f"data:{img_att.get('mime', 'image/png')};base64,{img_att['data']}"
                }},
            ]
            response_text = assistant.ask_with_content(content_parts, prompt, model_override=model_override or None)
        else:
            response_text = assistant.ask(augmented_message, prompt, model_override=model_override or None)

        return jsonify({"response": response_text, "sources": sources})
    except Exception as e:
        log.error("Browser ask error: %s", e)
        return jsonify({"error": str(e)}), 500


@app.route("/api/browser/youtube/transcript", methods=["POST", "OPTIONS"])
def youtube_transcript():
    """Extract transcript from a YouTube video."""
    if request.method == "OPTIONS":
        return "", 204
    data = request.json or {}
    video_url = data.get("video_url", "").strip()

    if not video_url:
        return jsonify({"error": "No video_url provided"}), 400

    from core.tools.youtube import get_transcript
    result = get_transcript(video_url, data.get("lang", "en"))
    return jsonify(result)


@app.route("/api/browser/ask/stream", methods=["POST", "OPTIONS"])
def browser_ask_stream():
    """Copilot mode with SSE streaming: yield tokens as they arrive."""
    if request.method == "OPTIONS":
        return "", 204
    data = request.json or {}
    message = data.get("message", "").strip()
    page_context = data.get("page_context", {})
    model_override = data.get("model", "")

    if not message:
        return jsonify({"error": "No message provided"}), 400

    url = page_context.get("url", "")
    title = page_context.get("title", "")
    text = (page_context.get("visibleText", "") or "")[:3000]
    sources = []
    if url and not url.startswith("chrome"):
        domain = urlparse(url).netloc or ""
        sources.append({
            "url": url,
            "title": title or domain,
            "domain": domain,
            "favicon": f"https://www.google.com/s2/favicons?domain={domain}&sz=32",
        })

    augmented_message = f"""[Browser Context]
URL: {url}
Title: {title}
Page content (truncated): {text}

User question: {message}"""

    now = time.strftime('%A, %B %d, %Y at %I:%M %p')
    context = memory.get_context_summary()
    prompt = JARVIS_SYSTEM_PROMPT
    if context:
        prompt += "\n\n" + context
    augmented_message = f"[Current date/time: {now}] {augmented_message}"

    def generate():
        try:
            # Send sources as first event
            yield f"data: {json.dumps({'type': 'sources', 'sources': sources})}\n\n"
            for token in assistant.stream_ask(augmented_message, prompt, model_override=model_override or None):
                yield f"data: {json.dumps({'type': 'token', 'token': token})}\n\n"
            yield f"data: {json.dumps({'type': 'done'})}\n\n"
        except Exception as e:
            log.error("Stream error: %s", e)
            yield f"data: {json.dumps({'type': 'error', 'error': str(e)})}\n\n"

    return Response(generate(), mimetype="text/event-stream", headers={
        "Cache-Control": "no-cache",
        "X-Accel-Buffering": "no",
    })


@app.route("/api/browser/agent/start", methods=["POST", "OPTIONS"])
def browser_agent_start():
    """Start an agent mode session."""
    if request.method == "OPTIONS":
        return "", 204
    data = request.json or {}
    task = data.get("task", "").strip()
    page_context = data.get("page_context", {})

    if not task:
        return jsonify({"error": "No task provided"}), 400

    session_id = str(uuid.uuid4())
    max_steps = config.get("browser_agent_max_steps", 15)

    agent = BrowserAgent(
        task=task,
        initial_context=page_context,
        openai_client=tts_client,
        model=config.get("openai_model", "gpt-4o-mini"),
        max_steps=max_steps,
    )
    _browser_agents[session_id] = agent

    log.info("Browser agent started: %s — task: %s", session_id[:8], task[:80])
    return jsonify({"session_id": session_id, "status": "started"})


@app.route("/api/browser/agent/step", methods=["POST", "OPTIONS"])
def browser_agent_step():
    """Execute one step of the agent loop."""
    if request.method == "OPTIONS":
        return "", 204
    data = request.json or {}
    session_id = data.get("session_id", "")
    observation = data.get("observation", {})

    agent = _browser_agents.get(session_id)
    if not agent:
        return jsonify({"error": "Invalid or expired session"}), 404

    result = agent.step(observation)

    # Clean up finished sessions
    if result.get("type") == "finish":
        _browser_agents.pop(session_id, None)
        log.info("Browser agent finished: %s", session_id[:8])

    return jsonify(result)


@app.route("/api/browser/agent/stop", methods=["POST", "OPTIONS"])
def browser_agent_stop():
    """Stop an agent session."""
    if request.method == "OPTIONS":
        return "", 204
    data = request.json or {}
    session_id = data.get("session_id", "")

    if session_id in _browser_agents:
        del _browser_agents[session_id]
        log.info("Browser agent stopped: %s", session_id[:8])

    return jsonify({"status": "stopped"})


# --- Playwright Agent Endpoints ---

import asyncio
import threading

def _run_playwright_agent(session_id: str, agent: JarvisPlaywrightAgent):
    """Run Playwright agent in a background thread with its own event loop."""
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        result = loop.run_until_complete(agent.run())
        _playwright_tasks[session_id] = {
            "status": result.get("status", "completed"),
            "result": result.get("result", ""),
            "steps": result.get("steps", []),
            "elapsed": result.get("elapsed", 0),
            "error": result.get("error", ""),
        }
    except Exception as e:
        _playwright_tasks[session_id] = {
            "status": "error",
            "error": str(e),
            "steps": [],
            "elapsed": 0,
        }
    finally:
        loop.close()
        _playwright_agents.pop(session_id, None)


@app.route("/api/browser/playwright/start", methods=["POST", "OPTIONS"])
def playwright_agent_start():
    """Start a Playwright autonomous agent."""
    if request.method == "OPTIONS":
        return "", 204
    data = request.json or {}
    task = data.get("task", "").strip()
    headless = data.get("headless", config.get("playwright_headless", False))
    model = data.get("model", config.get("playwright_model", "gpt-4o"))
    start_url = data.get("start_url", "")

    if not task:
        return jsonify({"error": "No task provided"}), 400

    full_task = task
    if start_url:
        full_task = f"Go to {start_url} and then: {task}"

    session_id = str(uuid.uuid4())

    agent = JarvisPlaywrightAgent(
        task=full_task,
        openai_api_key=config.get("openai_api_key", ""),
        model=model,
        headless=headless,
        user_data_dir=config.get("playwright_user_data_dir", ""),
        max_steps=config.get("playwright_max_steps", 20),
        use_vision=True,
    )

    _playwright_agents[session_id] = agent
    _playwright_tasks[session_id] = {"status": "running", "steps": [], "result": "", "error": ""}

    # Run in background thread
    thread = threading.Thread(target=_run_playwright_agent, args=(session_id, agent), daemon=True)
    thread.start()

    log.info("Playwright agent started: %s — task: %s", session_id[:8], task[:80])
    return jsonify({"session_id": session_id, "status": "running"})


@app.route("/api/browser/playwright/status", methods=["POST", "OPTIONS"])
def playwright_agent_status():
    """Get Playwright agent status and progress."""
    if request.method == "OPTIONS":
        return "", 204
    data = request.json or {}
    session_id = data.get("session_id", "")

    # Check if still running
    agent = _playwright_agents.get(session_id)
    task_data = _playwright_tasks.get(session_id)

    if not task_data:
        return jsonify({"error": "Invalid or expired session"}), 404

    response = {
        "status": task_data.get("status", "unknown"),
        "steps": agent.steps if agent else task_data.get("steps", []),
        "result": task_data.get("result", ""),
        "error": task_data.get("error", ""),
        "elapsed": task_data.get("elapsed", 0),
    }

    return jsonify(response)


@app.route("/api/browser/playwright/screenshot", methods=["POST", "OPTIONS"])
def playwright_agent_screenshot():
    """Get current screenshot from running Playwright agent."""
    if request.method == "OPTIONS":
        return "", 204
    data = request.json or {}
    session_id = data.get("session_id", "")

    agent = _playwright_agents.get(session_id)
    if not agent:
        return jsonify({"screenshot": ""}), 200

    screenshot = agent.last_screenshot
    return jsonify({"screenshot": screenshot})


@app.route("/api/browser/playwright/stop", methods=["POST", "OPTIONS"])
def playwright_agent_stop():
    """Stop a running Playwright agent."""
    if request.method == "OPTIONS":
        return "", 204
    data = request.json or {}
    session_id = data.get("session_id", "")

    agent = _playwright_agents.get(session_id)
    if agent:
        loop = asyncio.new_event_loop()
        try:
            loop.run_until_complete(agent.stop())
        finally:
            loop.close()
        _playwright_agents.pop(session_id, None)
        log.info("Playwright agent stopped: %s", session_id[:8])

    if session_id in _playwright_tasks:
        _playwright_tasks[session_id]["status"] = "stopped"

    return jsonify({"status": "stopped"})


if __name__ == "__main__":
    log.info("Starting Jarvis Web Dashboard on http://127.0.0.1:5000")
    socketio.run(app, host="127.0.0.1", port=5000, debug=config.get("debug_mode", False), allow_unsafe_werkzeug=True)
