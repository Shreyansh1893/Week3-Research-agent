# Research Desk — Week 3

A persistent research agent with sessions, project rules, file tools, web tools, and Hugging Face paper tools.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
cp .env.example .env
```

Fill `.env` with your keys.

## Run

One-shot:

```bash
python3 agent.py "What is Q-learning?"
```

REPL:

```bash
python3 agent.py
```

TUI:

```bash
python3 agent.py --tui
```

List sessions:

```bash
python3 agent.py --list-sessions
```

Resume:

```bash
python3 agent.py --session <session_id>
```

## Layout

```text
agent.py
  Agent and REPLAgent

tui.py
  TUIAgent and Textual UI

tools/files.py
  read_file, write_file, list_files, edit_file

tools/web.py
  web_search, web_fetch

tools/papers.py
  paper_search, read_paper

.agent/sessions/
  saved conversations

notes/
  saved research notes
```
