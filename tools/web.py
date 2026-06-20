"""Week 2 web tools: Serper search + page fetch."""

from __future__ import annotations

import os
from typing import Any

import requests
from markdownify import markdownify as md

try:
    import trafilatura
except Exception:  # pragma: no cover
    trafilatura = None

MAX_FETCH_CHARS = 12_000
SERPER_URL = "https://google.serper.dev/search"


def web_search(query: str, num_results: int = 5) -> dict[str, Any]:
    """Search the web using Serper. Returns title, URL, and snippet."""
    try:
        api_key = os.environ.get("SERPER_API_KEY")
        if not api_key:
            return {"error": "Missing SERPER_API_KEY in .env"}

        num_results = max(1, min(int(num_results), 10))

        response = requests.post(
            SERPER_URL,
            headers={"X-API-KEY": api_key, "Content-Type": "application/json"},
            json={"q": query, "num": num_results},
            timeout=20,
        )

        if response.status_code != 200:
            return {"error": f"Serper error {response.status_code}: {response.text[:500]}"}

        data = response.json()
        organic = data.get("organic", [])
        results: list[dict[str, str]] = []

        for item in organic[:num_results]:
            results.append({
                "title": item.get("title", ""),
                "url": item.get("link", ""),
                "snippet": item.get("snippet", ""),
            })

        return {"content": results, "query": query}

    except Exception as e:
        return {"error": str(e)}


def web_fetch(url: str) -> dict[str, Any]:
    """Fetch a web page and return readable markdown/text, truncated."""
    try:
        response = requests.get(
            url,
            headers={"User-Agent": "ResearchDesk/1.0"},
            timeout=25,
        )

        if response.status_code != 200:
            return {"error": f"Fetch error {response.status_code}: {response.text[:500]}"}

        html = response.text
        content = None

        if trafilatura is not None:
            content = trafilatura.extract(html, include_links=True, include_tables=True)

        if not content:
            content = md(html)

        content = content.strip()
        truncated = False

        if len(content) > MAX_FETCH_CHARS:
            content = content[:MAX_FETCH_CHARS]
            truncated = True

        return {
            "content": content,
            "url": url,
            "truncated": truncated,
        }

    except Exception as e:
        return {"error": str(e)}
