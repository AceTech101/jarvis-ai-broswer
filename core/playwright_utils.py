"""Playwright utility functions for Jarvis browser agent."""

import base64
import logging
from playwright.async_api import Page

log = logging.getLogger(__name__)


async def get_axtree_compact(page: Page, max_items: int = 150) -> str:
    """Get a compact Accessibility Tree snapshot with numbered IDs.

    Returns format like:
        [1] heading "Search Results"
        [2] link "Python Tutorial" -> https://...
        [3] textbox "Search" value=""
        [4] button "Submit"
    """
    try:
        snapshot = await page.accessibility.snapshot()
        if not snapshot:
            return "[No accessibility tree available]"

        lines = []
        counter = [0]

        def walk(node, depth=0):
            if counter[0] >= max_items:
                return
            role = node.get("role", "")
            name = node.get("name", "")
            value = node.get("value", "")

            # Skip generic/redundant roles
            if role in ("none", "generic", "presentation", "group") and not name:
                for child in node.get("children", []):
                    walk(child, depth)
                return

            counter[0] += 1
            idx = counter[0]
            indent = "  " * depth

            parts = [f"{indent}[{idx}] {role}"]
            if name:
                parts.append(f'"{name[:80]}"')
            if value:
                parts.append(f'value="{value[:40]}"')
            if role == "link" and node.get("name"):
                # Try to get href from description
                desc = node.get("description", "")
                if desc:
                    parts.append(f"-> {desc[:100]}")

            lines.append(" ".join(parts))

            for child in node.get("children", []):
                walk(child, depth + 1)

        walk(snapshot)
        return "\n".join(lines) if lines else "[Empty page]"
    except Exception as e:
        log.warning("AXTree extraction failed: %s", e)
        return f"[AXTree error: {e}]"


async def take_screenshot_b64(page: Page, full_page: bool = False) -> str:
    """Take a screenshot and return as base64 string."""
    try:
        screenshot_bytes = await page.screenshot(full_page=full_page, type="jpeg", quality=70)
        return base64.b64encode(screenshot_bytes).decode("utf-8")
    except Exception as e:
        log.warning("Screenshot failed: %s", e)
        return ""


async def extract_page_data(page: Page) -> dict:
    """Extract structured page information."""
    try:
        data = await page.evaluate("""() => ({
            url: window.location.href,
            title: document.title,
            text: (document.body?.innerText || '').slice(0, 8000),
            links: Array.from(document.querySelectorAll('a[href]')).slice(0, 50).map(a => ({
                text: (a.innerText || '').trim().slice(0, 80),
                href: a.href,
            })).filter(l => l.text),
            forms: Array.from(document.querySelectorAll('form')).length,
            images: Array.from(document.querySelectorAll('img')).length,
        })""")
        return data
    except Exception as e:
        log.warning("Page data extraction failed: %s", e)
        return {"url": page.url, "title": "", "text": "", "links": [], "forms": 0, "images": 0}


async def wait_for_stable(page: Page, timeout: int = 5000):
    """Wait for page to become stable (no pending navigations or network)."""
    try:
        await page.wait_for_load_state("domcontentloaded", timeout=timeout)
        await page.wait_for_load_state("networkidle", timeout=timeout)
    except Exception:
        pass  # Timeout is OK — page may have long-polling
