"""Browser Agent — observe→plan→act loop with strict JSON actions."""

import json
import logging
from openai import OpenAI
from core.browser_safety import BrowserSafetyValidator
from core.browser_actions import parse_action

log = logging.getLogger(__name__)

AGENT_SYSTEM_PROMPT = """\
You are a browser automation agent. You execute tasks step-by-step in a real web browser.

Each step, you receive the current page state (URL, title, visible text, interactive elements).
You must respond with ONLY a valid JSON object — no prose, no markdown, no explanation outside the JSON.

Response format:
{
  "thought": "brief reasoning about what to do next",
  "action": {
    "type": "click|type|scroll|navigate|extract|finish",
    ...action-specific fields
  }
}

Action types and their fields:
- click: {"type":"click", "selector":"CSS selector", "description":"what this does"}
- type: {"type":"type", "selector":"CSS selector", "text":"text to type", "press_enter":true/false}
- scroll: {"type":"scroll", "direction":"up|down|top|bottom", "pixels":500}
- navigate: {"type":"navigate", "url":"https://..."}
- extract: {"type":"extract", "selector":"CSS selector or null for body", "question":"what to extract"}
- finish: {"type":"finish", "reason":"why task is done", "success":true/false}

RULES:
- Use the interactive elements list to find the right selector. Prefer id-based selectors.
- One action per response. Be precise.
- If a page is loading or hasn't changed, use scroll or wait before retrying.
- When the task is complete, use finish.
- If you cannot complete the task, use finish with success:false.
"""


class BrowserAgent:
    """Autonomous browser agent using observe→plan→act loop."""

    def __init__(self, task: str, initial_context: dict, openai_client: OpenAI,
                 model: str = "gpt-4o-mini", max_steps: int = 15):
        self.task = task
        self.openai_client = openai_client
        self.model = model
        self.max_steps = max_steps
        self.step_count = 0
        self.history = []  # list of {"observation": ..., "response": ...}
        self.safety = BrowserSafetyValidator()

        # Store initial context
        self.initial_context = initial_context

    def step(self, observation: dict) -> dict:
        """Execute one step: observe current page → ask LLM → return action."""
        self.step_count += 1

        if self.step_count > self.max_steps:
            return {
                "type": "finish",
                "thought": "Maximum steps reached",
                "action": {"type": "finish", "reason": "Reached maximum steps limit", "success": False},
                "step": self.step_count,
            }

        # Build messages for OpenAI
        messages = [
            {"role": "system", "content": AGENT_SYSTEM_PROMPT},
            {"role": "user", "content": f"TASK: {self.task}"},
        ]

        # Add history (previous steps)
        for entry in self.history[-8:]:  # Keep last 8 steps to avoid token limits
            messages.append({"role": "assistant", "content": json.dumps(entry["response"])})
            obs_summary = self._summarize_observation(entry.get("next_observation", {}))
            messages.append({"role": "user", "content": obs_summary})

        # Add current observation
        obs_text = self._summarize_observation(observation)
        messages.append({"role": "user", "content": obs_text})

        try:
            response = self.openai_client.chat.completions.create(
                model=self.model,
                messages=messages,
                response_format={"type": "json_object"},
                temperature=0.1,  # Low temp for deterministic actions
            )

            raw = response.choices[0].message.content
            plan = json.loads(raw)
            thought = plan.get("thought", "")
            action = plan.get("action", {})

            log.info("Agent step %d — thought: %s", self.step_count, thought[:100])
            log.info("Agent step %d — action: %s", self.step_count, json.dumps(action)[:200])

            # Validate action with Pydantic
            try:
                parsed = parse_action(action)
                action = parsed.model_dump()
            except Exception as e:
                log.warning("Action validation failed: %s", e)
                return {
                    "type": "error",
                    "thought": thought,
                    "message": f"Invalid action: {e}",
                    "step": self.step_count,
                }

            # Safety check
            is_safe, reason = self.safety.validate(action, observation)
            if not is_safe:
                log.warning("Action blocked by safety: %s", reason)
                # Store in history so agent knows it was blocked
                self.history.append({
                    "response": plan,
                    "next_observation": {"blocked": reason},
                })
                return {
                    "type": "needs_confirmation",
                    "thought": thought,
                    "action": action,
                    "message": reason,
                    "requires_confirmation": True,
                    "step": self.step_count,
                }

            # Store in history
            self.history.append({
                "response": plan,
                "next_observation": observation,
            })

            return {
                "type": action.get("type", "unknown"),
                "thought": thought,
                "action": action,
                "step": self.step_count,
            }

        except json.JSONDecodeError as e:
            log.error("Agent returned invalid JSON: %s", e)
            return {
                "type": "error",
                "message": "Agent returned invalid response",
                "step": self.step_count,
            }
        except Exception as e:
            log.error("Agent step failed: %s", e)
            return {
                "type": "error",
                "message": str(e),
                "step": self.step_count,
            }

    def _summarize_observation(self, obs: dict) -> str:
        """Build a concise text description of the current page state."""
        if not obs:
            return "No observation available."

        if "blocked" in obs:
            return f"Previous action was BLOCKED: {obs['blocked']}"

        url = obs.get("url", "unknown")
        title = obs.get("title", "")
        text = (obs.get("visibleText", "") or "")[:1500]
        elements = obs.get("interactiveElements", [])

        # Format interactive elements concisely
        el_lines = []
        for el in elements[:50]:  # Limit to 50 elements
            parts = [f"[{el.get('tag', '?')}]"]
            if el.get("text"):
                parts.append(f'"{el["text"]}"')
            if el.get("type"):
                parts.append(f"type={el['type']}")
            if el.get("href"):
                parts.append(f"href={el['href'][:60]}")
            parts.append(f"sel={el.get('selector', '?')}")
            el_lines.append(" ".join(parts))

        elements_text = "\n".join(el_lines) if el_lines else "(no interactive elements found)"

        return f"""Current page:
URL: {url}
Title: {title}

Visible text (truncated):
{text}

Interactive elements:
{elements_text}

What is the next action?"""
