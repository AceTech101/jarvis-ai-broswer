import json
import logging
from openai import OpenAI
from core.backends.base import AssistantBackend
from core.tools import TOOL_DEFINITIONS, execute_tool

log = logging.getLogger(__name__)

MAX_TOOL_ROUNDS = 5  # Prevent infinite tool call loops


class OpenAIBackend(AssistantBackend):
    """OpenAI Chat Completions backend with streaming and function calling."""

    def __init__(self, config: dict):
        self.client = OpenAI(api_key=config["openai_api_key"])
        self.model = config.get("openai_model", "gpt-4o-mini")
        self.memory_limit = config.get("conversation_memory_limit", 20)
        self._history: list[dict] = []
        self.tool_context = {}
        log.info("OpenAI backend initialized (model: %s, tools: %d)", self.model, len(TOOL_DEFINITIONS))

    def set_tool_context(self, context: dict):
        """Set context needed by tools (openai_client, memory, workspace_dir)."""
        self.tool_context = context

    def ask(self, message: str, system_prompt: str, model_override: str = None) -> str:
        """Send message and get full response with tool support."""
        try:
            self._history.append({"role": "user", "content": message})
            self._trim_history()

            model = model_override or self.model
            messages = [{"role": "system", "content": system_prompt}, *self._history]

            for _ in range(MAX_TOOL_ROUNDS):
                response = self.client.chat.completions.create(
                    model=model, messages=messages, tools=TOOL_DEFINITIONS,
                )
                choice = response.choices[0]

                if choice.finish_reason == "tool_calls" and choice.message.tool_calls:
                    messages.append(choice.message)
                    for tool_call in choice.message.tool_calls:
                        result = execute_tool(tool_call.function.name, tool_call.function.arguments, self.tool_context)
                        messages.append({
                            "role": "tool",
                            "tool_call_id": tool_call.id,
                            "content": result,
                        })
                    continue

                reply = choice.message.content or ""
                self._history.append({"role": "assistant", "content": reply})
                return reply

            return "I seem to be stuck in a loop, Sir. Let me try a different approach."

        except Exception as e:
            log.error("OpenAI API error: %s", e)
            return "I apologize, Sir. I encountered a communication error."

    def ask_with_content(self, content_parts: list, system_prompt: str, model_override: str = None) -> str:
        """Send a multi-part message (text + images) for vision models."""
        try:
            self._history.append({"role": "user", "content": content_parts})
            self._trim_history()

            model = model_override or self.model
            messages = [{"role": "system", "content": system_prompt}, *self._history]

            response = self.client.chat.completions.create(
                model=model, messages=messages,
            )
            reply = response.choices[0].message.content or ""
            self._history.append({"role": "assistant", "content": reply})
            return reply

        except Exception as e:
            log.error("OpenAI vision API error: %s", e)
            return "I apologize, Sir. I encountered an error processing the image."

    def stream_ask(self, message: str, system_prompt: str, model_override: str = None):
        """Send message and yield response tokens. Handles tool calls before streaming final response."""
        self._history.append({"role": "user", "content": message})
        self._trim_history()

        model = model_override or self.model
        messages = [{"role": "system", "content": system_prompt}, *self._history]

        for _ in range(MAX_TOOL_ROUNDS):
            # Non-streaming call to check for tool calls
            response = self.client.chat.completions.create(
                model=model, messages=messages, tools=TOOL_DEFINITIONS,
            )
            choice = response.choices[0]

            if choice.finish_reason == "tool_calls" and choice.message.tool_calls:
                messages.append(choice.message)
                for tool_call in choice.message.tool_calls:
                    log.info("Tool call: %s(%s)", tool_call.function.name, tool_call.function.arguments[:100])
                    result = execute_tool(tool_call.function.name, tool_call.function.arguments, self.tool_context)
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": result,
                    })
                continue

            # No tool calls — now stream the final response token-by-token
            stream = self.client.chat.completions.create(
                model=model, messages=messages, stream=True,
            )
            full_text = ""
            for chunk in stream:
                delta = chunk.choices[0].delta if chunk.choices else None
                if delta and delta.content:
                    full_text += delta.content
                    yield delta.content
            if full_text:
                self._history.append({"role": "assistant", "content": full_text})
            return

        yield "I seem to be stuck in a loop, Sir. Let me try a different approach."

    def _trim_history(self):
        if len(self._history) > self.memory_limit:
            self._history = self._history[-self.memory_limit:]

    def clear_history(self) -> None:
        self._history.clear()

    def get_history(self) -> list[dict]:
        return list(self._history)
