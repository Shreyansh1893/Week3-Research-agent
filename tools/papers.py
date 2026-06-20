"""Hugging Face Papers API tools for arXiv-style paper search and read."""

from __future__ import annotations

import os
import re
from typing import Any
from urllib.parse import quote, urlparse

import requests

HF_BASE = "https://huggingface.co"
MAX_PAPER_CHARS = 15_000


def _headers() -> dict[str, str]:
    headers = {"User-Agent": "ResearchDesk/1.0"}
    token = os.environ.get("HF_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def normalize_arxiv_id(value: str) -> str:
    """Normalize arXiv IDs from raw IDs, arXiv URLs, PDF URLs, or HF paper URLs."""
    text = str(value).strip()
    text = text.split("?")[0].split("#")[0].strip().rstrip("/")

    if text.endswith(".pdf"):
        text = text[:-4]

    parsed = urlparse(text)
    if parsed.netloc:
        path = parsed.path.strip("/")
        if "arxiv.org" in parsed.netloc:
            path = path.replace("abs/", "").replace("pdf/", "")
            text = path
        elif "huggingface.co" in parsed.netloc and path.startswith("papers/"):
            text = path.replace("papers/", "", 1)

    # New arXiv style: 2205.14135 or 2205.14135v2. Strip version for consistency.
    match = re.search(r"(\d{4}\.\d{4,5})(?:v\d+)?", text)
    if match:
        return match.group(1)

    # Old arXiv style: cs/9901001 or cs/9901001v1.
    old_style = re.search(r"([a-z-]+(?:\.[A-Z]{2})?/\d{7})(?:v\d+)?", text, re.IGNORECASE)
    if old_style:
        return old_style.group(1)

    return text


def _paper_from_item(item: dict[str, Any]) -> dict[str, Any]:
    # HF search results sometimes wrap data in {"paper": {...}}.
    paper = item.get("paper") if isinstance(item.get("paper"), dict) else item

    paper_id = (
        paper.get("id")
        or paper.get("paperId")
        or paper.get("arxivId")
        or paper.get("arxiv_id")
        or paper.get("_id")
        or ""
    )

    title = paper.get("title") or paper.get("name") or "Untitled"

    authors_value = paper.get("authors") or []
    authors: list[str] = []
    if isinstance(authors_value, list):
        for author in authors_value[:8]:
            if isinstance(author, dict):
                authors.append(author.get("name", ""))
            else:
                authors.append(str(author))

    snippet = (
        paper.get("summary")
        or paper.get("abstract")
        or item.get("snippet")
        or item.get("description")
        or ""
    )

    paper_id = normalize_arxiv_id(str(paper_id)) if paper_id else ""
    url = f"https://arxiv.org/abs/{paper_id}" if paper_id else paper.get("url", "")

    return {
        "id": paper_id,
        "title": title,
        "authors": authors,
        "snippet": snippet[:700],
        "url": url,
    }


def paper_search(query: str, limit: int = 5) -> dict[str, Any]:
    """Search Hugging Face Papers by keyword and return compact results."""
    try:
        limit = max(1, min(int(limit), 20))
        response = requests.get(
            f"{HF_BASE}/api/papers/search",
            params={"q": query, "limit": limit},
            headers=_headers(),
            timeout=25,
        )

        if response.status_code != 200:
            return {"error": f"HF paper_search error {response.status_code}: {response.text[:500]}"}

        data = response.json()

        if isinstance(data, list):
            raw_items = data
        elif isinstance(data, dict):
            raw_items = data.get("papers") or data.get("results") or data.get("items") or []
        else:
            raw_items = []

        papers = [_paper_from_item(item) for item in raw_items[:limit] if isinstance(item, dict)]

        return {
            "content": papers,
            "query": query,
            "note": "Use read_paper(id) for metadata and paper markdown. If missing on HF, fall back to web_search/web_fetch on arxiv.org.",
        }

    except Exception as e:
        return {"error": str(e)}


def read_paper(paper_id: str) -> dict[str, Any]:
    """Read paper metadata and markdown content from Hugging Face Papers."""
    try:
        arxiv_id = normalize_arxiv_id(paper_id)
        encoded_id = quote(arxiv_id, safe="")

        meta_response = requests.get(
            f"{HF_BASE}/api/papers/{encoded_id}",
            headers=_headers(),
            timeout=25,
        )

        metadata: dict[str, Any] = {}
        if meta_response.status_code == 200:
            metadata = meta_response.json()
        elif meta_response.status_code == 404:
            return {
                "error": (
                    f"Paper {arxiv_id} is not indexed on Hugging Face Papers. "
                    f"Fall back to web_fetch('https://arxiv.org/abs/{arxiv_id}')."
                ),
                "id": arxiv_id,
                "url": f"https://arxiv.org/abs/{arxiv_id}",
            }
        else:
            return {"error": f"HF metadata error {meta_response.status_code}: {meta_response.text[:500]}"}

        md_response = requests.get(
            f"{HF_BASE}/papers/{encoded_id}.md",
            headers=_headers(),
            timeout=30,
        )

        markdown_content = ""
        md_status = md_response.status_code

        if md_response.status_code == 200:
            markdown_content = md_response.text.strip()
        else:
            markdown_content = (
                metadata.get("summary")
                or metadata.get("abstract")
                or "Markdown content not available. Only metadata was found."
            )

        truncated = False
        if len(markdown_content) > MAX_PAPER_CHARS:
            markdown_content = markdown_content[:MAX_PAPER_CHARS]
            truncated = True

        title = metadata.get("title") or "Untitled"
        authors_value = metadata.get("authors") or []
        authors: list[str] = []
        if isinstance(authors_value, list):
            for author in authors_value[:12]:
                if isinstance(author, dict):
                    authors.append(author.get("name", ""))
                else:
                    authors.append(str(author))

        return {
            "content": markdown_content,
            "id": arxiv_id,
            "title": title,
            "authors": authors,
            "url": f"https://arxiv.org/abs/{arxiv_id}",
            "hf_url": f"https://huggingface.co/papers/{arxiv_id}",
            "metadata": metadata,
            "markdown_status": md_status,
            "truncated": truncated,
        }

    except Exception as e:
        return {"error": str(e)}
