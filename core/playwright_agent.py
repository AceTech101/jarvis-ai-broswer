"""Jarvis Playwright Agent — autonomous browser automation using browser-use."""

import asyncio
import logging
import time
from pathlib import Path
from typing import Callable, Optional

from browser_use import Agent, Browser
from browser_use.llm.openai.chat import ChatOpenAI

from core.playwright_utils import take_screenshot_b64

log = logging.getLogger(__name__)


class JarvisPlaywrightAgent:
    """Autonomous browser agent powered by browser-use + Playwright.

    Wraps the browser-use Agent with:
    - Persistent browser profiles (stays logged in)
    - Screenshot capture for live preview
    - Step-by-step progress tracking
    - Configurable headless/headful modes
    """

    def __init__(
        self,
        task: str,
        openai_api_key: str,
        model: str = "gpt-4o",
        headless: bool = False,
        user_data_dir: Optional[str] = None,
        max_steps: int = 20,
        use_vision: bool = True,
        on_step: Optional[Callable] = None,
    ):
        self.task = task
        self.model = model
        self.headless = headless
        self.user_data_dir = user_data_dir
        self.max_steps = max_steps
        self.use_vision = use_vision
        self.on_step = on_step  # callback(step_num, thought, action, screenshot_b64)

        self._llm = ChatOpenAI(
            model=model,
            api_key=openai_api_key,
            temperature=0.2,
        )

        self._browser: Optional[Browser] = None
        self._agent: Optional[Agent] = None
        self._stopped = False
        self._steps: list[dict] = []
        self._last_screenshot: str = ""
        self._start_time: float = 0

    async def run(self) -> dict:
        """Run the full autonomous task. Returns result dict."""
        self._start_time = time.time()
        self._stopped = False
        self._steps = []

        try:
            # Create browser with persistent profile
            browser_kwargs = {
                "headless": self.headless,
            }
            if self.user_data_dir:
                Path(self.user_data_dir).mkdir(parents=True, exist_ok=True)
                browser_kwargs["user_data_dir"] = self.user_data_dir

            self._browser = Browser(**browser_kwargs)

            # Create agent
            self._agent = Agent(
                task=self.task,
                llm=self._llm,
                browser=self._browser,
                use_vision=self.use_vision,
                max_actions_per_step=3,
                register_new_step_callback=self._step_callback,
                register_done_callback=self._done_callback,
            )

            log.info("Playwright agent starting: %s (model=%s, headless=%s)", self.task[:80], self.model, self.headless)

            # Run the agent
            result = await self._agent.run(max_steps=self.max_steps)

            elapsed = time.time() - self._start_time
            log.info("Playwright agent finished in %.1fs with %d steps", elapsed, len(self._steps))

            # Extract final result
            final_result = result.final_result() if result else None

            return {
                "status": "completed",
                "result": final_result or "Task completed",
                "steps": self._steps,
                "elapsed": round(elapsed, 1),
                "screenshot": self._last_screenshot,
            }

        except Exception as e:
            log.error("Playwright agent error: %s", e)
            return {
                "status": "error",
                "error": str(e),
                "steps": self._steps,
                "elapsed": round(time.time() - self._start_time, 1),
            }
        finally:
            await self.close()

    async def _step_callback(self, browser_state, agent_output, step_num):
        """Called after each agent step with state and action info."""
        try:
            thought = ""
            actions = []

            if agent_output:
                if hasattr(agent_output, "current_state") and agent_output.current_state:
                    state = agent_output.current_state
                    thought = getattr(state, "next_goal", "") or getattr(state, "thought", "") or ""
                if hasattr(agent_output, "actions") and agent_output.actions:
                    for a in agent_output.actions:
                        action_str = str(a) if a else ""
                        actions.append(action_str[:200])

            # Capture screenshot
            screenshot = ""
            if browser_state and hasattr(browser_state, "screenshot"):
                screenshot = browser_state.screenshot or ""
                self._last_screenshot = screenshot

            step_data = {
                "step": step_num,
                "thought": thought[:300],
                "actions": actions,
                "screenshot": screenshot[:100] + "..." if screenshot else "",
                "url": getattr(browser_state, "url", "") if browser_state else "",
            }
            self._steps.append(step_data)

            # Fire external callback if provided
            if self.on_step:
                try:
                    if asyncio.iscoroutinefunction(self.on_step):
                        await self.on_step(step_num, thought, actions, screenshot)
                    else:
                        self.on_step(step_num, thought, actions, screenshot)
                except Exception as e:
                    log.warning("Step callback error: %s", e)

        except Exception as e:
            log.warning("Step callback processing error: %s", e)

    async def _done_callback(self, history):
        """Called when agent finishes."""
        log.info("Playwright agent done callback — %d history items", len(history) if history else 0)

    async def get_screenshot(self) -> str:
        """Get current browser screenshot as base64."""
        if self._agent and hasattr(self._agent, "browser_session"):
            session = self._agent.browser_session
            if session:
                try:
                    page = await session.get_current_page()
                    if page:
                        return await take_screenshot_b64(page)
                except Exception as e:
                    log.warning("Screenshot capture failed: %s", e)
        return self._last_screenshot

    async def stop(self):
        """Stop the running agent."""
        self._stopped = True
        if self._agent:
            try:
                self._agent.stop()
            except Exception as e:
                log.warning("Agent stop error: %s", e)

    async def close(self):
        """Close the browser."""
        if self._browser:
            try:
                await self._browser.close()
            except Exception as e:
                log.warning("Browser close error: %s", e)
            self._browser = None

    @property
    def steps(self) -> list[dict]:
        return list(self._steps)

    @property
    def last_screenshot(self) -> str:
        return self._last_screenshot

    @property
    def is_running(self) -> bool:
        return not self._stopped and self._agent is not None
