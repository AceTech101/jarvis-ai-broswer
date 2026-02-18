"""Browser automation tool — allows Jarvis to spawn Playwright agents from chat."""

import asyncio
import json
import logging
from pathlib import Path

log = logging.getLogger(__name__)

TOOL_DEFINITION = {
    "type": "function",
    "function": {
        "name": "browser_task",
        "description": "Perform an autonomous browser task using a real browser. Use this for: searching the web, filling out forms, extracting data from websites, comparing prices, booking things, or any task that requires browsing multiple pages. The browser will open and complete the task autonomously.",
        "parameters": {
            "type": "object",
            "properties": {
                "task": {
                    "type": "string",
                    "description": "Detailed description of what to do in the browser. Be specific about what to search, what sites to visit, what data to extract.",
                },
                "start_url": {
                    "type": "string",
                    "description": "URL to start from (optional). If not provided, starts from Google.",
                },
            },
            "required": ["task"],
        },
    },
}


def execute(arguments: str, context: dict) -> str:
    """Execute a browser automation task. Runs synchronously by spawning an async event loop."""
    try:
        args = json.loads(arguments)
    except json.JSONDecodeError:
        return json.dumps({"error": "Invalid arguments"})

    task = args.get("task", "").strip()
    start_url = args.get("start_url", "")

    if not task:
        return json.dumps({"error": "No task provided"})

    openai_api_key = ""
    openai_client = context.get("openai_client")
    if openai_client and hasattr(openai_client, "api_key"):
        openai_api_key = openai_client.api_key

    if not openai_api_key:
        return json.dumps({"error": "OpenAI API key not available for browser agent"})

    model = context.get("playwright_model", "gpt-4o")
    headless = context.get("playwright_headless", False)
    user_data_dir = context.get("playwright_user_data_dir", "")

    # Add start URL to task if provided
    full_task = task
    if start_url:
        full_task = f"Go to {start_url} and then: {task}"

    try:
        from core.playwright_agent import JarvisPlaywrightAgent

        agent = JarvisPlaywrightAgent(
            task=full_task,
            openai_api_key=openai_api_key,
            model=model,
            headless=headless,
            user_data_dir=user_data_dir if user_data_dir else None,
            max_steps=15,
            use_vision=True,
        )

        # Run in event loop
        loop = asyncio.new_event_loop()
        try:
            result = loop.run_until_complete(agent.run())
        finally:
            loop.close()

        return json.dumps({
            "status": result.get("status", "unknown"),
            "result": result.get("result", "No result"),
            "steps_taken": len(result.get("steps", [])),
            "elapsed_seconds": result.get("elapsed", 0),
        })

    except ImportError as e:
        return json.dumps({"error": f"Playwright not installed: {e}"})
    except Exception as e:
        log.error("Browser task error: %s", e)
        return json.dumps({"error": str(e)})
