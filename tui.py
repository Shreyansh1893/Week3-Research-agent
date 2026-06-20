"""Textual wrapper for Research Desk.

Agent logic stays in agent.py. This file only owns the UI.
"""

from __future__ import annotations

import asyncio
from typing import Any, Callable

from textual import on
from textual.app import App, ComposeResult
from textual.widgets import Footer, Header, Input, RichLog

from agent import Agent


class TUIAgent(Agent):
    

    def __init__(self, *args: Any, **kwargs: Any):
        super().__init__(*args, **kwargs)
        self.emit_callback: Callable[[str, dict[str, Any]], None] | None = None

    def _emit(self, event: str, **data: Any) -> None:
        if self.emit_callback:
            self.emit_callback(event, data)

    def run(self) -> None:
        ResearchDeskApp(self).run()


class ResearchDeskApp(App):
    CSS = """
    Screen {
        layout: vertical;
    }

    #chat_log {
        height: 1fr;
        border: solid $accent;
    }

    #input {
        height: 3;
    }
    """

    BINDINGS = [("ctrl+q", "quit", "Quit")]

    def __init__(self, agent: TUIAgent):
        super().__init__()
        self.agent = agent
        self.agent.emit_callback = self.handle_agent_event

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        yield RichLog(id="chat_log", wrap=True, markup=True)
        yield Input(placeholder="Ask Research Desk...", id="input")
        yield Footer()

    def on_mount(self) -> None:
        log = self.query_one("#chat_log", RichLog)
        log.write(f"[bold]Research Desk[/bold] session {self.agent.session_id}: {self.agent.title}")
        log.write("Type your question below. Press Ctrl+Q to quit.\n")

    def handle_agent_event(self, event: str, data: dict[str, Any]) -> None:
        if event == "tool_call":
            name = data.get("name")
            self.call_from_thread(self.query_one("#chat_log", RichLog).write, f"[dim][tool] {name}[/dim]")

    @on(Input.Submitted)
    def on_input_submitted(self, event: Input.Submitted) -> None:
        prompt = event.value.strip()
        if not prompt:
            return

        input_box = self.query_one("#input", Input)
        log = self.query_one("#chat_log", RichLog)

        input_box.value = ""
        input_box.disabled = True

        log.write(f"[bold cyan]You:[/bold cyan] {prompt}")
        self.run_worker(self.ask_agent(prompt), exclusive=True)

    async def ask_agent(self, prompt: str) -> None:
        input_box = self.query_one("#input", Input)
        log = self.query_one("#chat_log", RichLog)

        try:
            answer = await asyncio.to_thread(self.agent.chat, prompt)
            log.write(f"[bold green]Assistant:[/bold green] {answer}\n")
        except Exception as e:
            log.write(f"[red]Error:[/red] {e}")
        finally:
            input_box.disabled = False
            input_box.focus()
