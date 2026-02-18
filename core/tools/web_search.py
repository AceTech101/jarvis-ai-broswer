"""Web search via DuckDuckGo."""

import logging
from duckduckgo_search import DDGS

log = logging.getLogger(__name__)


def search_web(query: str, max_results: int = 5) -> list[dict]:
    """Search the web using DuckDuckGo and return results."""
    try:
        with DDGS() as ddgs:
            results = list(ddgs.text(query, max_results=max_results))
        return [
            {
                "title": r.get("title", ""),
                "url": r.get("href", ""),
                "snippet": r.get("body", ""),
            }
            for r in results
        ]
    except Exception as e:
        log.error("Web search failed: %s", e)
        return [{"error": f"Search failed: {str(e)}"}]
