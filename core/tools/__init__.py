"""Jarvis Tool Registry — defines all function-calling tools for OpenAI."""

import json
import logging
from core.tools.web_search import search_web
from core.tools.image_gen import generate_image
from core.tools.file_ops import read_file, write_file, list_files
from core.tools.code_runner import run_python
from core.tools.spotify import search_spotify, get_recommendations
from core.tools import browser_auto
from core.tools import youtube as youtube_tool

log = logging.getLogger(__name__)

# OpenAI function definitions
TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "Search the internet using DuckDuckGo. Use this when the user asks about current events, news, facts you're unsure about, or anything that needs up-to-date information.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "The search query",
                    },
                    "max_results": {
                        "type": "integer",
                        "description": "Maximum number of results to return (default 5)",
                        "default": 5,
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "generate_image",
            "description": "Generate an image using DALL-E based on a text description. Use when the user asks you to create, draw, or generate an image.",
            "parameters": {
                "type": "object",
                "properties": {
                    "prompt": {
                        "type": "string",
                        "description": "Detailed description of the image to generate",
                    },
                    "size": {
                        "type": "string",
                        "enum": ["1024x1024", "1024x1792", "1792x1024"],
                        "description": "Image size (default 1024x1024)",
                        "default": "1024x1024",
                    },
                },
                "required": ["prompt"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read the contents of a file from Josh's workspace directory.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "File path relative to the workspace directory",
                    },
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Write content to a file in Josh's workspace directory. Creates the file if it doesn't exist.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "File path relative to the workspace directory",
                    },
                    "content": {
                        "type": "string",
                        "description": "Content to write to the file",
                    },
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": "List files and directories in Josh's workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Directory path relative to workspace (default: root of workspace)",
                        "default": ".",
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_python",
            "description": "Execute Python code and return the output. Use for calculations, data processing, or running scripts.",
            "parameters": {
                "type": "object",
                "properties": {
                    "code": {
                        "type": "string",
                        "description": "Python code to execute",
                    },
                },
                "required": ["code"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "remember",
            "description": "Save information to long-term memory. Use when Josh tells you something important to remember — preferences, facts, notes, tasks.",
            "parameters": {
                "type": "object",
                "properties": {
                    "category": {
                        "type": "string",
                        "enum": ["preference", "fact", "note", "task"],
                        "description": "Type of memory",
                    },
                    "key": {
                        "type": "string",
                        "description": "Short label for the memory (e.g., 'favorite_color', 'birthday')",
                    },
                    "value": {
                        "type": "string",
                        "description": "The information to remember",
                    },
                },
                "required": ["category", "key", "value"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "recall",
            "description": "Search long-term memory for stored information. Use when Josh asks about something he previously told you, or when you need context from past conversations.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "What to search for in memory",
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "forget",
            "description": "Remove something from long-term memory.",
            "parameters": {
                "type": "object",
                "properties": {
                    "key": {
                        "type": "string",
                        "description": "The memory key to forget",
                    },
                },
                "required": ["key"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "spotify_search",
            "description": "Search Spotify for songs, artists, or albums. Use when Josh asks about music, wants song recommendations, or asks you to find a track.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Search query (song name, artist, etc.)",
                    },
                    "search_type": {
                        "type": "string",
                        "enum": ["track", "artist", "album"],
                        "description": "Type of search (default: track)",
                        "default": "track",
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "spotify_recommend",
            "description": "Get song recommendations based on a song or artist name. Use when Josh asks for music suggestions or says 'play something like...'",
            "parameters": {
                "type": "object",
                "properties": {
                    "seed_query": {
                        "type": "string",
                        "description": "A song or artist to base recommendations on",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Number of recommendations (default 5)",
                        "default": 5,
                    },
                },
                "required": ["seed_query"],
            },
        },
    },
    browser_auto.TOOL_DEFINITION,
    youtube_tool.TOOL_DEFINITION,
]


def execute_tool(name: str, arguments: str, context: dict) -> str:
    """Execute a tool by name and return the result as a string."""
    try:
        args = json.loads(arguments) if isinstance(arguments, str) else arguments
    except json.JSONDecodeError:
        return json.dumps({"error": f"Invalid arguments: {arguments}"})

    try:
        if name == "web_search":
            results = search_web(args["query"], args.get("max_results", 5))
            return json.dumps(results)

        elif name == "generate_image":
            openai_client = context.get("openai_client")
            result = generate_image(openai_client, args["prompt"], args.get("size", "1024x1024"))
            return json.dumps(result)

        elif name == "read_file":
            workspace = context.get("workspace_dir", "workspace")
            result = read_file(workspace, args["path"])
            return json.dumps(result)

        elif name == "write_file":
            workspace = context.get("workspace_dir", "workspace")
            result = write_file(workspace, args["path"], args["content"])
            return json.dumps(result)

        elif name == "list_files":
            workspace = context.get("workspace_dir", "workspace")
            result = list_files(workspace, args.get("path", "."))
            return json.dumps(result)

        elif name == "run_python":
            result = run_python(args["code"])
            return json.dumps(result)

        elif name == "remember":
            memory = context.get("memory")
            if memory:
                result = memory.remember(args["category"], args["key"], args["value"])
                return json.dumps(result)
            return json.dumps({"error": "Memory system not available"})

        elif name == "recall":
            memory = context.get("memory")
            if memory:
                result = memory.recall(args["query"])
                return json.dumps(result)
            return json.dumps({"error": "Memory system not available"})

        elif name == "forget":
            memory = context.get("memory")
            if memory:
                result = memory.forget(args["key"])
                return json.dumps(result)
            return json.dumps({"error": "Memory system not available"})

        elif name == "spotify_search":
            spotify_id = context.get("spotify_client_id", "")
            spotify_secret = context.get("spotify_client_secret", "")
            if not spotify_id or not spotify_secret:
                return json.dumps({"error": "Spotify not configured. Add SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET to .env"})
            result = search_spotify(spotify_id, spotify_secret, args["query"], args.get("search_type", "track"))
            return json.dumps(result)

        elif name == "spotify_recommend":
            spotify_id = context.get("spotify_client_id", "")
            spotify_secret = context.get("spotify_client_secret", "")
            if not spotify_id or not spotify_secret:
                return json.dumps({"error": "Spotify not configured. Add SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET to .env"})
            result = get_recommendations(spotify_id, spotify_secret, args["seed_query"], args.get("limit", 5))
            return json.dumps(result)

        elif name == "browser_task":
            return browser_auto.execute(arguments, context)

        elif name == "youtube_transcript":
            result = youtube_tool.get_transcript(args["video_url"], args.get("lang", "en"))
            return json.dumps(result)

        else:
            return json.dumps({"error": f"Unknown tool: {name}"})

    except Exception as e:
        log.error("Tool %s failed: %s", name, e)
        return json.dumps({"error": str(e)})
