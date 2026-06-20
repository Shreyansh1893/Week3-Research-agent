"""Research Desk Week 3: persistent research agent with tools and sessions."""

from __future__ import annotations

import argparse
import json
import os
import sys
import uuid
from datetime import datetime, timezone
from typing import Any, Callable

from dotenv import load_dotenv
from openai import OpenAI

from tools import files as file_tools
from tools.files import edit_file, list_files, read_file, write_file
from tools.papers import paper_search, read_paper
from tools.web import web_fetch, web_search

load_dotenv()

MAX_ITERATIONS = int(os.environ.get("MAX_ITERATIONS", "10"))
MODEL = os.environ.get("MODEL", "deepseek/deepseek-v4-flash:free")
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

BASE_PROMPT = """You are Research Desk, a helpful research assistant.

You can use tools to search the web, read pages, search academic papers, read papers, and manage notes/files.

Tool routing:
- For ML, CS, AI, or academic literature questions: use paper_search first, then read_paper.
- If a paper is not available on Hugging Face Papers: use web_search/web_fetch for arxiv.org pages.
- For current events, blogs, product docs, and normal webpages: use web_search, then web_fetch.
- For saving research notes: use write_file inside notes/.
- For updating existing notes/files: read_file first, then edit_file.
- For recalling past notes: list_files("notes", "*.md") first, then read_file.

Rules:
- Cite sources inline using markdown links like [title](url).
- Prefer primary sources and official docs.
- Do not read protected files such as .env.
- On tool error, try a safer path or a different relevant tool.
""".strip()

AGENTS_PATHS = ("AGENTS.md", os.path.join(".agent", "AGENTS.md"))

_client: OpenAI | None = None


def get_client() -> OpenAI:
    
    global _client

    if _client is None:
        api_key = os.environ.get("OPENROUTER_API_KEY")
        if not api_key:
            raise RuntimeError("Missing OPENROUTER_API_KEY in .env")

        _client = OpenAI(
            base_url=OPENROUTER_BASE_URL,
            api_key=api_key,
        )

    return _client


# -----------------------------
# Session store
# -----------------------------


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def sessions_dir(workspace: str) -> str:
    return os.path.join(workspace, ".agent", "sessions")


def session_path(workspace: str, session_id: str) -> str:
    return os.path.join(sessions_dir(workspace), f"{session_id}.json")


def create_session(workspace: str) -> str:
    
    os.makedirs(sessions_dir(workspace), exist_ok=True)

    while True:
        session_id = uuid.uuid4().hex[:8]
        path = session_path(workspace, session_id)
        if not os.path.exists(path):
            break

    timestamp = now_iso()
    data = {
        "id": session_id,
        "title": "Untitled",
        "created_at": timestamp,
        "updated_at": timestamp,
        "messages": [],
    }

    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)

    return session_id


def load_session(workspace: str, session_id: str) -> dict[str, Any]:
    path = session_path(workspace, session_id)

    if not os.path.exists(path):
        raise FileNotFoundError(f"No session found with id: {session_id}")

    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_session(workspace: str, session_id: str, messages: list[dict[str, Any]], title: str = "Untitled") -> None:
    os.makedirs(sessions_dir(workspace), exist_ok=True)
    path = session_path(workspace, session_id)
    timestamp = now_iso()

    created_at = timestamp
    if os.path.exists(path):
        try:
            old = load_session(workspace, session_id)
            created_at = old.get("created_at", timestamp)
        except Exception:
            pass

    data = {
        "id": session_id,
        "title": title,
        "created_at": created_at,
        "updated_at": timestamp,
        "messages": messages,
    }

    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def list_sessions(workspace: str) -> list[dict[str, Any]]:
    os.makedirs(sessions_dir(workspace), exist_ok=True)
    result: list[dict[str, Any]] = []

    for filename in os.listdir(sessions_dir(workspace)):
        if not filename.endswith(".json"):
            continue

        path = os.path.join(sessions_dir(workspace), filename)
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)

            result.append({
                "id": data.get("id"),
                "title": data.get("title", "Untitled"),
                "updated_at": data.get("updated_at"),
            })
        except Exception:
            continue

    result.sort(key=lambda item: item.get("updated_at") or "", reverse=True)
    return result


def build_system_prompt(workspace: str) -> str:
    """Load base prompt plus AGENTS.md rules."""
    parts = [BASE_PROMPT]

    for relative_path in AGENTS_PATHS:
        full_path = os.path.abspath(os.path.join(workspace, relative_path))

        if os.path.commonpath([workspace, full_path]) != workspace:
            continue

        if os.path.isfile(full_path):
            with open(full_path, "r", encoding="utf-8") as f:
                rules = f.read().strip()

            if rules:
                parts.append(f"## Project rules from {relative_path}\n{rules}")
            break

    return "\n\n".join(parts)


# -----------------------------
# Tool schemas
# -----------------------------

TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "Search the web using Serper. Use this before web_fetch for current events, blogs, docs, or arXiv fallback.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search query."},
                    "num_results": {"type": "integer", "description": "Number of results, 1-10.", "default": 5},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "web_fetch",
            "description": "Fetch a webpage URL and return readable text/markdown. Use after web_search unless the URL is provided by the user.",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "URL to fetch."},
                },
                "required": ["url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "paper_search",
            "description": "Search Hugging Face Papers for ML/CS/AI academic papers. Returns compact paper results.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Paper search query."},
                    "limit": {"type": "integer", "description": "Number of papers, 1-20.", "default": 5},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_paper",
            "description": "Read metadata and markdown content for a Hugging Face indexed arXiv paper. Accepts arXiv ID or URL.",
            "parameters": {
                "type": "object",
                "properties": {
                    "paper_id": {"type": "string", "description": "arXiv ID or paper URL."},
                },
                "required": ["paper_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read a workspace file with line numbers. Use start_line and read_lines for pagination.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Workspace-relative file path."},
                    "start_line": {"type": "integer", "description": "First line to read, 1-indexed.", "default": 1},
                    "read_lines": {"type": "integer", "description": "Number of lines to read.", "default": 200},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Create or overwrite a workspace file. Best for new notes in notes/.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Workspace-relative output path."},
                    "content": {"type": "string", "description": "Complete file content."},
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": "List files inside a workspace directory using glob patterns. Use before reading unknown paths.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Directory path.", "default": "."},
                    "pattern": {"type": "string", "description": "Glob pattern like *, *.py, *.md, **/*.py.", "default": "*"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit_file",
            "description": "Edit a file using line numbers from read_file. Supports replace, delete, append and returns a diff preview.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Workspace-relative file path."},
                    "operation": {"type": "string", "enum": ["replace", "delete", "append"]},
                    "start_line": {"type": "integer", "description": "Replace/delete first line. Append inserts after this line; 0 means before line 1."},
                    "end_line": {"type": "integer", "description": "Replace/delete final line."},
                    "content": {"type": "string", "description": "New content for replace/append."},
                },
                "required": ["path", "operation", "start_line"],
            },
        },
    },
]


# -----------------------------
# Agent classes
# -----------------------------

class Agent:
    

    def __init__(self, workspace: str | None = None, session_id: str | None = None):
        if workspace is None:
            workspace = os.environ.get("WORKSPACE_ROOT", ".")

        self.workspace = os.path.abspath(workspace)
        os.makedirs(self.workspace, exist_ok=True)
        os.makedirs(os.path.join(self.workspace, "notes"), exist_ok=True)
        os.makedirs(sessions_dir(self.workspace), exist_ok=True)

        file_tools.set_workspace(self.workspace)

        self.tool_map: dict[str, Callable[..., dict[str, Any]]] = {
            "web_search": web_search,
            "web_fetch": web_fetch,
            "paper_search": paper_search,
            "read_paper": read_paper,
            "read_file": read_file,
            "write_file": write_file,
            "list_files": list_files,
            "edit_file": edit_file,
        }

        if session_id:
            data = load_session(self.workspace, session_id)
            self.session_id = session_id
            self.title = data.get("title", "Untitled")
            self.messages = data.get("messages", [])
        else:
            self.session_id = create_session(self.workspace)
            self.title = "Untitled"
            self.messages: list[dict[str, Any]] = []

        if not self.messages:
            self.messages.append({
                "role": "system",
                "content": build_system_prompt(self.workspace),
            })
            self.save()

    def save(self) -> None:
        save_session(self.workspace, self.session_id, self.messages, self.title)

    def chat(self, user_message: str) -> str:
        
        self.messages.append({"role": "user", "content": user_message})

        if self.title == "Untitled":
            self.title = self._simple_title(user_message)

        try:
            answer = self._run_loop()
        finally:
            self.save()

        return answer

    def run_once(self, prompt: str) -> str:
        return self.chat(prompt)

    def _run_loop(self) -> str:
        
        for _ in range(MAX_ITERATIONS):
            try:
                response = get_client().chat.completions.create(
                    model=MODEL,
                    messages=self.messages,
                    tools=TOOLS,
                    tool_choice="auto",
                )
            except Exception as e:
                return f"Model/API error: {e}"

            assistant_message = response.choices[0].message
            assistant_dict = assistant_message.model_dump(exclude_none=True)
            self.messages.append(assistant_dict)
            self.save()

            tool_calls = assistant_message.tool_calls
            if not tool_calls:
                return assistant_message.content or ""

            for tool_call in tool_calls:
                self._emit(
                    "tool_call",
                    name=tool_call.function.name,
                    arguments=tool_call.function.arguments,
                )

                result = self.dispatch(tool_call)

                self.messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": result,
                })
                self.save()

        return "I stopped because the agent reached the maximum tool-call limit."

    def dispatch(self, tool_call: Any) -> str:
        """Route model tool call to a Python function and return JSON string."""
        name = tool_call.function.name
        raw_args = tool_call.function.arguments or "{}"

        try:
            args = json.loads(raw_args)
        except json.JSONDecodeError:
            return json.dumps({"error": f"Invalid JSON arguments: {raw_args}"})

        if name not in self.tool_map:
            return json.dumps({"error": f"Unknown tool: {name}"})

        try:
            result = self.tool_map[name](**args)
            return json.dumps(result, ensure_ascii=False)
        except TypeError as e:
            return json.dumps({"error": f"Wrong arguments for {name}: {e}"})
        except Exception as e:
            return json.dumps({"error": str(e)})

    def _emit(self, event: str, **data: Any) -> None:
        """Presentation hook. Subclasses can override for logging."""
        pass

    def _simple_title(self, user_message: str) -> str:
        title = " ".join(user_message.strip().split())[:60]
        return title or "Untitled"


class REPLAgent(Agent):
    

    def run(self) -> None:
        print(f"Research Desk [session {self.session_id}: {self.title}]")
        print("Commands: /quit, /sessions, /resume <id>, /help")

        while True:
            try:
                user_input = input("> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break

            if not user_input:
                continue

            if user_input in {"/quit", "/exit"}:
                break

            if user_input == "/help":
                print("/sessions = list saved sessions")
                print("/resume <id> = switch to a previous session")
                print("/quit = exit")
                continue

            if user_input == "/sessions":
                sessions = list_sessions(self.workspace)
                if not sessions:
                    print("No saved sessions yet.")
                else:
                    for item in sessions:
                        print(f"{item['id']}  {item['updated_at']}  {item['title']}")
                continue

            if user_input.startswith("/resume "):
                new_id = user_input.split(maxsplit=1)[1].strip()
                try:
                    data = load_session(self.workspace, new_id)
                    self.session_id = new_id
                    self.title = data.get("title", "Untitled")
                    self.messages = data.get("messages", [])
                    print(f"Resumed session {self.session_id}: {self.title}")
                except Exception as e:
                    print(f"Could not resume: {e}")
                continue

            print(self.chat(user_input))
            print()

    def _emit(self, event: str, **data: Any) -> None:
        if event == "tool_call":
            print(f"  [tool] {data.get('name')}", file=sys.stderr)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Research Desk agent")
    parser.add_argument("prompt", nargs="*", help="One-shot prompt")
    parser.add_argument("--session", help="Resume a session ID")
    parser.add_argument("--workspace", default=os.environ.get("WORKSPACE_ROOT", "."), help="Safe workspace root")
    parser.add_argument("--list-sessions", action="store_true", help="List saved sessions and exit")
    parser.add_argument("--tui", action="store_true", help="Run Textual TUI")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    workspace = os.path.abspath(args.workspace)

    if args.list_sessions:
        print(json.dumps(list_sessions(workspace), indent=2))
        return

    if args.tui:
        from tui import TUIAgent

        agent = TUIAgent(workspace=workspace, session_id=args.session)
        agent.run()
        return

    agent = REPLAgent(workspace=workspace, session_id=args.session)

    if args.prompt:
        print(agent.run_once(" ".join(args.prompt)))
    else:
        agent.run()


if __name__ == "__main__":
    main()
