"""gateways.tui.hydra_app — Textual TUI for HydraAgent.

Three-panel layout (Claude Code / arcade-edition style):

  ┌──────────────────────────────────────────────────────────────────┐
  │   ▄█▄  H Y D R A  ▄█▄                                            │
  │                  agent                                            │
  ├─ SCROLLING RUNTIME LIVE STREAM ─────────────── ▲ UP / DOWN ▼ ────┤
  │  [🐉 <model>] ▶ thinking…                                          │
  │  ✓ bash › git status (0.0s)                                       │
  │  ✓ glob › **/*.zig (3.1s)                                         │
  │  ✓ fs_read › /src/main.zig (0.1s)                                 │
  │  …                                                  (auto-scroll) │
  ├─ FIXED CHAT & INPUT (15 LINES) ───────────────────────────────────┤
  │  [User] » previous question                                       │
  │  [HYDRA] » previous answer                                        │
  │  …                                                                │
  │  HYDRA [User] » █                                          [SEND] │
  └──────────────────────────────────────────────────────────────────┘

The scrolling runtime never blocks the input — AgentLoop runs in a Textual
Worker (background thread) and posts events via the message pump.
"""
from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path
from typing import Callable

import pyfiglet
from rich.markup import escape as escape_markup
from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal
from textual.app import ScreenStackError
from textual.css.query import NoMatches
# textual 8.2.7 removed MouseWheel; use MouseScrollUp/Down (direction-encoded events).
# Guarded import keeps the module loadable on older textual that still has MouseWheel.
try:
    from textual.events import MouseScrollDown, MouseScrollUp
except ImportError:  # older textual (<= pre-8.x)
    MouseScrollDown = MouseScrollUp = None  # type: ignore[assignment,misc]
from textual import events
from textual.message import Message
from textual.reactive import reactive
from textual.widgets import Input, RichLog, Static, TextArea

from hydra.intake import CONVO, STEERING, classify
from hydra.loop import AgentLoop, LoopStep, LoopResult, Tool
from hydra.operator_auth import OperatorAuth, OperatorAuthError, render_qr_ascii
from hydra.providers import provider_options  # noqa: E402
from hydra.work_executor import (
    detect_runaway,
    guard_work_turn,
    is_work_kind,
    resolve_work_model,
)
from gateways.tui.auth_commands import parse_auth_command


_SLASH_HINTS: tuple[tuple[str, str], ...] = (
    ("/plan", "toggle or update live bottom plan steps"),
    ("/help", "show commands and keyboard shortcuts"),
    ("/clear", "clear chat scrollback"),
    ("/audit", "run workspace security & code audit"),
    ("/capabilities", "inspect loaded tools & runtime capabilities"),
    ("/skills", "list and inspect installed skills"),
    ("/root", "show or change active workspace root"),
    ("/local", "switch to local model profile"),
    ("/cloud", "switch to cloud model profile"),
    ("/status", "inspect approval & YOLO authority mode"),
    ("/live", "run live-research turn with citations"),
    ("/restart", "cleanly restart Hydra TUI"),
)


def _match_slash_hints(prefix: str) -> list[tuple[str, str]]:
    """Return matching slash commands for a typed `/` prefix."""
    token = prefix.strip().split()[0].lower() if prefix.strip() else ""
    if not token.startswith("/"):
        return []
    return [item for item in _SLASH_HINTS if item[0].startswith(token)]


class ChatInput(TextArea):
    """The operator's multiline chat box.

    Enter SUBMITS the whole buffer (posts ``ChatInput.Submitted``); Shift+Enter inserts a
    NEWLINE without submitting. Ctrl+J is a newline fallback for terminals that don't send
    a distinct shift+enter (no Kitty keyboard protocol). Up/Down cycles command history on
    single-line buffers, and Tab autocompletes slash commands.
    """

    class Submitted(Message):
        """Posted on Enter. Carries the full (possibly multiline) text."""

        def __init__(self, value: str) -> None:
            self.value = value
            super().__init__()

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._history: list[str] = []
        self._history_idx: int | None = None
        self._draft_buffer: str = ""
        self._tab_matches: list[str] = []
        self._tab_idx: int = 0

    def record_history(self, text: str) -> None:
        """Record a non-empty submitted entry for Up/Down history cycling."""
        cleaned = text.strip()
        if cleaned and (not self._history or self._history[-1] != cleaned):
            self._history.append(cleaned)
        self._history_idx = None
        self._draft_buffer = ""
        self._tab_matches = []
        self._tab_idx = 0

    @property
    def value(self) -> str:
        """Alias for ``self.text`` — lets tests set widget content via ``widget.value = ...``."""
        return self.text

    @value.setter
    def value(self, text: str) -> None:
        self.text = text

    def _complete_slash(self) -> bool:
        raw = self.text.strip()
        if not raw.startswith("/") or "\n" in self.text:
            return False
        if not self._tab_matches or raw not in self._tab_matches:
            matches = [cmd for cmd, _ in _match_slash_hints(raw)]
            if not matches:
                return False
            self._tab_matches = matches
            self._tab_idx = 0
        else:
            self._tab_idx = (self._tab_idx + 1) % len(self._tab_matches)
        self.text = self._tab_matches[self._tab_idx]
        self.move_cursor((0, len(self.text)))
        return True

    def _cycle_history(self, direction: int) -> bool:
        if not self._history or "\n" in self.text:
            return False
        if direction < 0:
            if self._history_idx is None:
                self._draft_buffer = self.text
                self._history_idx = len(self._history) - 1
            elif self._history_idx > 0:
                self._history_idx -= 1
            self.text = self._history[self._history_idx]
        else:
            if self._history_idx is None:
                return False
            if self._history_idx < len(self._history) - 1:
                self._history_idx += 1
                self.text = self._history[self._history_idx]
            else:
                self._history_idx = None
                self.text = self._draft_buffer
        self.move_cursor((0, len(self.text)))
        return True

    async def _on_key(self, event: events.Key) -> None:
        if event.key == "enter":
            event.stop()
            event.prevent_default()
            self.post_message(self.Submitted(self.text))
            return
        if event.key in ("shift+enter", "ctrl+j"):
            event.stop()
            event.prevent_default()
            self.insert("\n")
            return
        if event.key == "tab" and self._complete_slash():
            event.stop()
            event.prevent_default()
            return
        if event.key == "up" and self._cycle_history(-1):
            event.stop()
            event.prevent_default()
            return
        if event.key == "down" and self._cycle_history(1):
            event.stop()
            event.prevent_default()
            return
        self._tab_matches = []
        await super()._on_key(event)


# ── Re-exec helper ────────────────────────────────────────────────────────
# Kept at module level so tests can monkeypatch gateways.tui.hydra_app._reexec_hydra
# without affecting the real os.execv.


def _reexec_hydra() -> None:
    """Re-exec the current process with the same executable and argv.

    This re-runs the exact command that launched Hydra — works for both
    ``python -m hydra ...`` and direct-script launches.

    IMPORTANT: only call this AFTER Textual's ``app.run()`` returns
    (terminal restored).  Never call from inside the running Textual loop.
    """
    import os
    import sys as _sys
    os.execv(_sys.executable, [_sys.executable] + _sys.argv)


# ── Visual constants ──────────────────────────────────────────────────────

CSS = """
Screen {
    background: #000000;
    color: #e8eef5;
    layout: vertical;
    overflow: hidden;  /* Prevent page-level scrolling */
}

#header-band {
    height: 10;
    background: #000000;
    border-bottom: solid #1e2a3a;
    padding: 0 1;
}
Screen.compact #header-band {
    height: 1;
}

/* Chat fills all available space between header and bottom dock */
#chat-stream {
    height: 1fr;
    background: #000000;
    color: #e8eef5;
    overflow-y: auto;  /* Only vertical scroll, contained within chat area */
    scrollbar-gutter: stable;
    scrollbar-color: #00e5ff #0c1018;
    scrollbar-color-hover: #00ff88 #0c1018;
    scrollbar-color-active: #00ff88 #0c1018;
    border: none;
    padding: 1 2;
}

/* Compact live plan strip docked directly above the composer */
#plan-bar {
    display: none;
    height: auto;
    max-height: 4;
    background: #070b12;
    color: #c8d4e6;
    border-top: solid #1e2a3a;
    padding: 0 2;
}
#plan-bar.visible {
    display: block;
}

#input-row {
    height: 3;
    background: #090d14;
    padding: 0 1;
    border-top: solid #1e2a3a;
}

#input-prompt {
    width: 19;
    color: #00e5ff;
    text-style: bold;
    background: #090d14;
    padding: 1 0 0 1;
}

#operator-input {
    background: #0f1520;
    color: #ffffff;
    border: tall #1e2a3a;
    height: 3;
    margin: 0 1 0 0;       /* gap before SEND → a clear right boundary */
    scrollbar-size: 1 1;
}

#operator-input:focus {
    border: tall #00e5ff;
}

/* Masked 6-digit code field — hidden until YOLO code entry swaps it in. */
#code-input {
    display: none;
    background: #0f1520;
    color: #00e5ff;
    border: tall #ffd166;
    height: 3;
    margin: 0 1 0 0;
}

#send-hint {
    width: 10;
    color: #00e5ff;
    text-style: bold;
    padding: 1 1 0 0;
    content-align: right middle;
}

#stat-bar {
    height: 1;
    background: #070b12;
    color: #a6b4c8;
    padding: 0 1;
}

#hint-bar {
    height: 1;
    background: #000000;
    color: #7c8ba1;
    padding: 0 1;
}
"""


# ── Banner ────────────────────────────────────────────────────────────────


# 5-headed dragon ASCII art template. {E1}…{E5} = eye glyphs (animated per
# frame); {W} = water ripple character (animated). Each row is the same
# width so the side-by-side composition with the HYDRA banner stays aligned.
_DRAGON_TEMPLATE = [
    r"    /\    /\    /\    /\    /\    ",
    r"   /{E1}{E1}\  /{E2}{E2}\  /{E3}{E3}\  /{E4}{E4}\  /{E5}{E5}\   ",
    r"   \__/  \__/  \__/  \__/  \__/   ",
    r"     \     \    |    /     /      ",
    r"      \_____\___|___/_____/       ",
    r"             █▓███▓█              ",
    r"              ▀▀▀▀▀               ",
    r"           {W}{W}{W}{W}{W}{W}{W}{W}{W}            ",
]

# Animation frames — eyes cycle through a glow/blink loop, water ripples
# alternate. Frame timing comes from set_interval below.
_DRAGON_FRAMES = [
    # (e1, e2, e3, e4, e5, water)
    ("◉", "◉", "◉", "◉", "◉", "≈"),  # all eyes open
    ("◉", "◉", "●", "◉", "◉", "~"),  # center dimming
    ("●", "◉", "─", "◉", "●", "≈"),  # center closed, edges dim
    ("◉", "●", "─", "●", "◉", "~"),  # center closed, mid closing
    ("◉", "◉", "●", "◉", "◉", "≈"),  # center reopening
    ("◉", "◉", "◉", "◉", "◉", "~"),  # all glow
    ("⊙", "◉", "◉", "◉", "⊙", "≈"),  # edges narrow
    ("◉", "◉", "◉", "◉", "◉", "~"),  # back to baseline
]

# Eye glyphs that should glow red (anything in this set styled bright red).
_GLOWING_EYES = {"◉", "●", "⊙", "○"}


def _render_dragon(frame_index: int) -> list[Text]:
    """Render one animation frame of the dragon as a list of styled Text rows."""
    e1, e2, e3, e4, e5, water = _DRAGON_FRAMES[frame_index % len(_DRAGON_FRAMES)]
    rows: list[Text] = []
    for template_row in _DRAGON_TEMPLATE:
        line = template_row.format(E1=e1, E2=e2, E3=e3, E4=e4, E5=e5, W=water)
        text = Text()
        for ch in line:
            if ch in _GLOWING_EYES:
                text.append(ch, style="bold #ff1744")  # glowing red eye
            elif ch == "─":
                text.append(ch, style="bold #6e0028")  # closed eye, dim red
            elif ch in "█▓":
                text.append(ch, style="bold #d04090")  # body, neon pink
            elif ch == "▀":
                text.append(ch, style="bold #9d2d70")
            elif ch == "≈" or ch == "~":
                text.append(ch, style="bold #00b8d4")  # water, cyan
            elif ch in r"/\_|":
                text.append(ch, style="#ff45a0")        # outline, hot pink
            else:
                text.append(ch)
        rows.append(text)
    return rows


def _build_neon_banner(
    model_label: str, status_label: str, *, dragon_frame: int = 0
) -> Text:
    """Header band: animated dragon + HYDRA banner + agent badge + status."""
    ascii_art = pyfiglet.figlet_format("HYDRA", font="ansi_shadow").rstrip("\n")
    hydra_lines = ascii_art.splitlines()
    gradient = ["#ff2d95", "#ff45a0", "#cc4fb8", "#9d59ce", "#6e63e3", "#3f6df9"]
    dragon_rows = _render_dragon(dragon_frame)
    dragon_width = len(_DRAGON_TEMPLATE[0])  # all template rows same width

    text = Text()
    rows = max(len(dragon_rows), len(hydra_lines))
    for i in range(rows):
        # left column: animated dragon (already styled)
        if i < len(dragon_rows):
            text.append_text(dragon_rows[i])
        else:
            text.append(" " * dragon_width)
        text.append("  ")  # spacer
        # right column: HYDRA banner (gradient)
        if i < len(hydra_lines):
            color = gradient[min(i, len(gradient) - 1)]
            text.append(hydra_lines[i], style=color)
        text.append("\n")
    # Sub-label
    text.append(" " * (dragon_width + 2), style="")
    text.append("agent", style="bold #00e5ff")
    text.append("  ·  ", style="#5a5070")
    text.append(model_label, style="bold #ff2d95")
    text.append("  ·  ", style="#5a5070")
    text.append(status_label, style="bold #00ff66")
    return text


def _build_stat_bar(
    *,
    tokens: str,
    iterations: int,
    tools: int,
    model: str,
    provider: str,
    mode: str,
    live: bool,
) -> Text:
    """Render the clean single-line telemetry/status strip below the input."""
    text = Text()
    if live:
        text.append(" ● LIVE ", style="bold #00ff88")
    else:
        text.append(" ○ READY ", style="bold #00e5ff")
    text.append("│ ", style="dim #334155")
    text.append(model, style="bold #e8eef5")
    text.append(f" @{provider}", style="#00e5ff")
    text.append("  │  ", style="dim #334155")
    text.append(f"iter:{iterations}", style="bold #cbd5e1")
    text.append(f"  tools:{tools}", style="#94a3b8")
    if tokens:
        text.append(f"  ctx:{tokens}", style="#94a3b8")
    text.append("  │  ", style="dim #334155")
    text.append(f"mode:{mode}", style="bold #ffd166")
    return text


def _build_plan_bar(steps: list[tuple[str, str]]) -> Text:
    """Render the compact bottom plan checklist strip."""
    text = Text()
    done_n = sum(1 for st, _ in steps if st == "done")
    text.append(f" PLAN ({done_n}/{len(steps)})  ", style="bold #00e5ff")
    icons = {"done": ("✓", "#00ff88"), "active": ("▶", "#ffd166"), "pending": ("○", "#64748b")}
    for idx, (status, title) in enumerate(steps[:4], start=1):
        glyph, color = icons.get(status, ("○", "#64748b"))
        text.append(f"{glyph} {idx}. {title}   ", style=color)
    if len(steps) > 4:
        text.append(f"+{len(steps) - 4} more", style="dim #64748b")
    return text


def _build_hint_bar(
    *,
    draft: str,
    live: bool,
    awaiting_code: bool,
    has_plan: bool,
) -> Text:
    """Render real, context-aware bottom keyboard & slash-command hints."""
    text = Text()
    if awaiting_code:
        text.append(" 6-digit code", style="bold #ffd166")
        text.append(" · ", style="dim #334155")
        text.append("Enter", style="bold #00e5ff")
        text.append(" unlock · ", style="#7c8ba1")
        text.append("Esc", style="bold #00e5ff")
        text.append(" cancel", style="#7c8ba1")
        return text
    if live:
        text.append(" ● working", style="bold #00ff88")
        text.append(" · streaming model & tool output · ", style="#7c8ba1")
        text.append("Ctrl+C", style="bold #ffd166")
        text.append(" interrupt", style="#7c8ba1")
        return text
    matches = _match_slash_hints(draft)
    if matches:
        text.append(" Tab", style="bold #00e5ff")
        text.append(" complete: ", style="#7c8ba1")
        for idx, (cmd, desc) in enumerate(matches[:3]):
            if idx:
                text.append("  ·  ", style="dim #334155")
            text.append(cmd, style="bold #e8eef5")
            text.append(f" {desc}", style="#7c8ba1")
        return text
    hints = [
        ("Enter", "send"),
        ("Shift+Enter", "newline"),
        ("Tab", "complete /cmd"),
        ("↑↓", "history"),
        ("/plan", "hide plan" if has_plan else "plan bar"),
        ("/audit", "audit"),
        ("/skills", "skills"),
        ("/help", "all cmds"),
        ("Ctrl+C", "quit"),
    ]
    for idx, (key, label) in enumerate(hints):
        if idx:
            text.append(" · ", style="dim #334155")
        text.append(f" {key}" if idx == 0 else key, style="bold #00e5ff")
        text.append(f" {label}", style="#7c8ba1")
    return text


# ── Messages from worker → UI ─────────────────────────────────────────────


# (Worker-thread → UI handoff uses self.call_from_thread directly.
# Earlier we routed through Message subclasses but Textual's handler
# discovery doesn't reliably match `on__foo` for `_Foo` private classes,
# which silently swallowed tool-step events. Direct call_from_thread is
# both simpler and never drops a step.)


# ── Tool-call presentation ────────────────────────────────────────────────

_TOOL_ICONS: dict[str, str] = {
    "bash": "💻", "fs_read": "📄", "fs_write": "✏️", "fs_edit": "✏️",
    "grep": "🔍", "glob": "🗂️", "list_directory": "📁",
    "http_fetch": "🌐", "browser_navigate": "🌐", "browser_snapshot": "📸",
    "skill_list": "📚", "skill_search": "🔎", "skill_show": "📖",
    "spawn_subagent": "🤖", "spawn_subagents": "🤖",
    "memory_remember": "🧠", "memory_recall": "🧠",
    "system_stats": "📊", "todo": "✅",
}


def _tool_summary(tool_name: str, args: dict | None, content: str | None) -> str:
    a = args or {}
    if tool_name == "bash":
        cmd = str(a.get("command", ""))
        return cmd[:64] + ("…" if len(cmd) > 64 else "")
    if tool_name in {"fs_read", "fs_write", "fs_edit"}:
        return str(a.get("path", ""))
    if tool_name == "grep":
        return str(a.get("pattern", ""))
    if tool_name == "glob":
        return str(a.get("pattern", ""))
    if tool_name in {"http_fetch", "browser_navigate"}:
        return str(a.get("url", ""))
    if tool_name in {"spawn_subagent", "spawn_subagents"}:
        tasks = a.get("tasks") or ([a.get("task")] if a.get("task") else [])
        return f"{len(tasks)} task(s)"
    return str(a.get("path", "") or a.get("name", "") or "")


_VIBE_PATH = Path(__file__).resolve().parents[2] / "VIBE.md"


def _load_vibe() -> str:
    """Read VIBE.md (the agent's voice/discipline). Empty string if missing.

    VIBE.md is the operator-editable persona file. Other agents may also
    edit it but only via the Telegram gate per VIBE.md §Gate.
    """
    try:
        return _VIBE_PATH.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def _augment_system_prompt(
    base: str, *, workspace_root: Path, tool_names: list[str], model: str = ""
) -> str:
    """Compose: VIBE.md + dynamic runtime context + base system prompt.

    VIBE.md owns the voice, tool-use discipline, and gate rules (edit
    that file to change agent behavior). Only the dynamic bits (cwd,
    tool inventory) are stitched in here.
    """
    vibe = _load_vibe()
    tool_inventory = ", ".join(sorted(tool_names)) if tool_names else "(none)"
    identity = (
        "You are Hydra, the local agent in this terminal. "
        "You are not a hosted vendor model and you do not claim to be one. "
        f"The active model rung for this session is {model or 'unset'}.\n"
    )
    runtime_block = (
        "\n\n═══ RUNTIME CONTEXT (system, dynamic per launch) ═══\n"
        f"{identity}"
        f"workspace: {workspace_root}\n"
        f"tools ({len(tool_names)}): {tool_inventory}\n"
        "Set HYDRA_REFLEX=1 to ask the decision tier before another model loop.\n"
        "═══════════════════════════════════════════════════════\n\n"
    )
    return (vibe + runtime_block + base) if vibe else (runtime_block + base)


# ── HydraApp ──────────────────────────────────────────────────────────────


class HydraApp(App[int]):
    """Textual app for HydraAgent — header + scrolling runtime + fixed chat."""

    CSS = CSS

    BINDINGS = [
        Binding("ctrl+c", "quit", "Quit", show=False),
        Binding("ctrl+d", "quit", "Quit", show=False),
        Binding("ctrl+l", "clear_runtime", "Clear runtime", show=True),
        Binding("pageup", "scroll_runtime_up", "Scroll up", show=True),
        Binding("pagedown", "scroll_runtime_down", "Scroll down", show=True),
        Binding("up", "scroll_up", "Scroll up", show=False),
        Binding("down", "scroll_down", "Scroll down", show=False),
        # ctrl+end reattaches scroll-follow — operator's manual "back to
        # newest" when they have scrolled up to read older turns.
        Binding("ctrl+end", "attach_follow", "Follow: on", show=True),
    ]

    operator_label: reactive[str] = reactive("User")

    def __init__(
        self,
        *,
        client,
        model: str,
        cfg,
        system_prompt: str,
        tools: list[Tool],
        workspace_root: Path | str | None = None,
        on_persist: Callable[[str, str], None] | None = None,
        on_command: Callable[[str], bool] | None = None,
        max_iterations: int = 200,  # UNLOCKED: iterate like Claude Code/Codex (operator: no iteration gates)
        timeout: float = 120.0,
        initial_request: str | None = None,
        initial_messages: list[dict] | None = None,
        notify_telegram: bool = False,
        env_dir: str | Path | None = None,
    ) -> None:
        super().__init__()
        self._provider_options = provider_options(env_dir)
        self.client = client
        self.model = model
        self.cfg = cfg
        self.tools = tools
        self.workspace_root = Path(workspace_root).expanduser().resolve() if workspace_root else Path.cwd()
        self._on_persist = on_persist
        self._on_command = on_command
        self._max_iterations = max_iterations
        self._timeout = timeout
        self._initial_request = (initial_request or "").strip() or None
        # Live-operator flag: True only when spawned via the real daemon launcher
        # (spawn-hydra / cmd_chat). Default is False so tests and audits NEVER
        # page the operator's Telegram. Only the live launch path sets this True.
        self._notify_telegram: bool = bool(notify_telegram)

        # Inject workspace + toolkit context into the system prompt so the
        # agent always knows where it is and what it can do. Without this
        # the model asks 'what's the repo root?' every turn.
        self._base_prompt = system_prompt
        self._rebind_tools = None
        self._switch_profile = None
        self._approve_always = False
        self.system_prompt = _augment_system_prompt(
            system_prompt,
            workspace_root=self.workspace_root,
            tool_names=[t.name for t in tools],
            model=model,
        )

        self._chat_messages: list[dict] = list(initial_messages or [])
        if not any(m.get("role") == "system" for m in self._chat_messages):
            self._chat_messages.insert(0, {"role": "system", "content": self.system_prompt})
        else:
            for m in self._chat_messages:
                if m.get("role") == "system":
                    m["content"] = self.system_prompt
                    break
        self._agent_loop = AgentLoop(client, model=model, system_prompt=self.system_prompt)
        # Operator authority (TOTP yolo). The same OperatorAuth the policy
        # layer reads via is_yolo_active — unlocking here flips real authority.
        self._auth = OperatorAuth()
        self._awaiting_yolo_code = False
        self._turn_in_flight = False
        self._provider_name = getattr(cfg, "name", "") or "hydra"
        self._chat_lines: list[tuple[str, str]] = []  # (role, content) history
        self._turn_start = 0.0
        # Scroll-follow state. When True (the resting state) every new write
        # scrolls the chat back to the bottom; the operator scrolls up to detach
        # and read older turns while the agent is still streaming. Detached is
        # indicated by `_follow_indicator()` and survives until they scroll back
        # to the bottom (or hit the explicit reattach binding). See
        # `_detach_from_follow` / `_attach_follow`.
        self._follow_chat: bool = True
        # Running stats for the bar
        self._stat_tokens_chars = 0
        self._stat_iterations = 0
        self._stat_tools = 0
        self._stat_live = False
        self._tools_used_this_turn = 0
        # Live bottom plan checklist: list of (status, title) tuples where
        # status is one of "pending", "active", "done".
        self._plan_steps: list[tuple[str, str]] = []
        self._plan_visible: bool = False
        # Dragon animation frame counter (tick'd by set_interval in on_mount)
        self._dragon_frame = 0
        # Dragon visual mode — the seam between "agent is idle" and "agent is
        # thinking". One of "idle" (eyes open, ambient cycle), "thinking"
        # (eyes closed/narrowed, shifted frame so the operator sees a
        # distinct visual seam), or "off" (tick is a no-op — used on focus
        # loss to stop the 350ms CPU churn while the operator is elsewhere).
        self._dragon_mode: str = "idle"
        # Set by /restart handler; checked by maybe_reexec() after run() returns.
        self._restart_requested = False
        # Tracks the current turn's intake class so on_turn_done can suppress
        # runtime chrome for plain conversation turns.
        self._active_intake: str = STEERING
        # Active model for the CURRENT turn — updated by _run_agent_loop_sync
        # from _route_for_kind so the stat bar shows the executor actually
        # running (cloud-planner for work turns, chat model for convo turns).
        self._active_model: str = self.model
        # Active provider for the CURRENT turn — mirrors _active_model so the
        # banner/stat-bar can show the right provider during a work turn.
        self._active_provider: str = self._provider_name
        # Cache of work-executor AgentLoops keyed by (provider, model) pair so
        # we build them once and reuse — mirrors elite.py:764 / _work_loops.
        self._work_loops: dict[tuple[str, str], AgentLoop] = {}
        # Work executor pair resolved ONCE at init so the header can always
        # display BOTH the chat model and the work model (even at rest, before
        # any work turn runs). Fail-soft: None if routing is offline/misconfigured.
        _work_pair = resolve_work_model("steering", **self._provider_options)
        if _work_pair is not None:
            self._work_provider: str | None = _work_pair[0]
            self._work_model: str | None = _work_pair[1]
        else:
            self._work_provider = None
            self._work_model = None

    # ── Layout ───────────────────────────────────────────────────────────

    def compose(self) -> ComposeResult:
        # Header banner (neon) — dragon animation drives by frame counter
        header = Static(self._render_banner(), id="header-band")
        yield header

        # ONE chat scrollback — fills everything between header and input.
        # User turns, agent replies, and tool calls all stream here as a
        # single conversation. Auto-scroll keeps the latest in view.
        # ONE chat scrollback — fills everything between header and input.
        # User turns, agent replies, and tool calls all stream here as a
        # single conversation. Auto-scroll keeps the latest in view.
        chat = RichLog(
            id="chat-stream",
            highlight=False,
            markup=True,
            wrap=True,
            auto_scroll=True,
            max_lines=4000,
        )
        chat.can_focus = False  # Don't steal focus from input, but still allow scroll
        yield chat

        # Compact live plan strip docked above input (hidden until active).
        yield Static("", id="plan-bar")

        # Input row — locked into the lower band. Stat + context-aware hint bars sit below.
        with Horizontal(id="input-row"):
            yield Static(
                f"HYDRA \\[{self.operator_label}] »",
                id="input-prompt",
            )
            yield ChatInput(
                id="operator-input",
                soft_wrap=True,
                show_line_numbers=False,
                tab_behavior="focus",
            )
            # Masked single-line field, shown only for 6-digit YOLO code entry.
            yield Input(password=True, id="code-input")
            yield Static("⮕ SEND", id="send-hint")

        # Telemetry bar + real context-aware bottom hints.
        yield Static(self._render_stat_bar(), id="stat-bar")
        yield Static(self._render_hint_bar(""), id="hint-bar")

    async def on_mount(self) -> None:
        self._install_approval_prompt()
        self._apply_layout()
        chat = self.query_one("#chat-stream", RichLog)
        # Build the model line — always show BOTH chat and work models so the
        # operator can see at a glance the active chat model and work executor.
        _chat_part = f"chat:{self.model}@{self._provider_name}"
        if self._work_model and self._work_model != self.model:
            _work_part = f"  ·  work:{self._work_model}@{self._work_provider}"
        else:
            _work_part = ""
        chat.write(
            "[bright_magenta]🐉 HYDRA[/bright_magenta]  "
            f"[dim]{_chat_part}{_work_part}  ·  tools={len(self.tools)}[/dim]"
        )
        chat.write(
            "[dim italic]  hey — just talk to me, or drop a task. "
            "shift+enter = new line, enter = send. ctrl+c to quit.[/dim italic]"
        )
        chat.write("")
        self.query_one("#operator-input", ChatInput).focus()

        # Animate the dragon — eye blink / glow cycle every 350ms
        self.set_interval(0.35, self._tick_dragon)

        # Seeded initial request becomes the first turn
        if self._initial_request:
            req = self._initial_request
            self._initial_request = None
            self._post_chat_line("user", req)
            self._submit_turn(req)

    def on_unmount(self) -> None:
        from hydra.policy import set_ui_approval

        if getattr(self, "_approval_installed", False):
            set_ui_approval(None)

    # ── Input handling ───────────────────────────────────────────────────

    async def on_chat_input_submitted(self, event: "ChatInput.Submitted") -> None:
        """Operator pressed Enter in the multiline chat box."""
        text = event.value.strip()
        try:
            box = self.query_one("#operator-input", ChatInput)
            if text:
                box.record_history(text)
            box.text = ""
        except (NoMatches, ScreenStackError):
            pass
        self._update_hint_bar("")
        if text:
            await self._process_submitted(text)

    async def on_input_submitted(self, event: Input.Submitted) -> None:
        """Only the masked #code-input fires this now (6-digit YOLO code entry)."""
        text = (event.value or "").strip()
        try:
            self.query_one("#code-input", Input).value = ""
        except (NoMatches, ScreenStackError):
            pass
        if text:
            await self._process_submitted(text)

    async def _process_submitted(self, text: str) -> None:
        """Route one submitted line (from chat or the code field): auth, slash, or turn."""
        # Operator auth first — including the "waiting for your code" state, so
        # the 6-digit code typed at the prompt is consumed here, not sent to
        # the model. (Bug fix: previously /yolo etc. fell through to chat.)
        auth_cmd = parse_auth_command(text, awaiting_code=self._awaiting_yolo_code)
        if auth_cmd.kind != "none":
            self._handle_auth(auth_cmd)
            return
        # Slash commands handled inline. A bare word such as "stop" is a
        # message to the agent, not an exit.
        if text.lower() in {"/exit", "/quit", "/stop"}:
            self.exit(0)
            return
        if text == "/help":
            self._show_help()
            return
        if text.lower().startswith("/live"):
            self._cmd_live(text)
            return
        if text == "/clear":
            self.action_clear_runtime()
            return
        if text == "/plan" or text.lower().startswith("/plan "):
            self._handle_plan_command(text)
            return
        if text == "/restart":
            self._do_restart()
            return
        if text.startswith("/"):
            if self._handle_public_command(text):
                return
            self._post_log(f"unknown command {escape_markup(text.split()[0])}, try /help")
            return
        self._post_chat_line("user", text)
        # Fabric §5 step 1: classify before we route.
        intake = classify(text, source="operator")
        self._submit_turn(text, intake.kind)

    def _submit_turn(self, user_text: str, intake_kind: str = STEERING) -> None:
        if self._turn_in_flight:
            self._post_log(
                "[yellow]⚠ a turn is already running — wait for it to finish[/yellow]"
            )
            return
        self._turn_in_flight = True
        self._stat_live = True
        self._update_stat_bar()
        self._turn_start = time.monotonic()
        # Dragon seam: idle -> thinking. The banner's eyes narrow so the
        # operator sees the model is working without watching the chat stream.
        self._set_dragon_thinking()
        self._active_intake = intake_kind
        self._tools_used_this_turn = 0  # we'll reveal chrome only if tools fire

        self.run_worker(
            self._run_agent_loop_async(user_text, intake_kind),
            exclusive=True,
            thread=True,
            name="agent-turn",
        )

    async def _run_agent_loop_async(self, user_text: str, intake_kind: str) -> None:
        """Run AgentLoop in a worker thread, then marshal completion to UI."""
        loop = asyncio.get_event_loop()
        try:
            result: LoopResult = await loop.run_in_executor(
                None, self._run_agent_loop_sync, user_text, intake_kind
            )
            self._handle_turn_done(result.final_response or "")
        except Exception as exc:
            self._handle_turn_error(str(exc))

    # ── Work-turn routing (ported from elite.py:742-776) ────────────────

    def _route_for_kind(self, kind: str) -> tuple[AgentLoop, str]:
        """Return the (loop, model) to run for this turn's intake kind.

        WORK turns (steering/collab — profiles that declare an ``executor``) run
        on the build / most-capable tool-calling executor resolved from
        model_routing (cloud-planner), NOT the chat model that only narrates.
        This is the confabulation fix: the chat model would print
        "I successfully connected to the remote server" with ZERO tool calls; the executor
        actually calls tools.

        Fail-soft: if the work model can't be resolved/built (offline, bad
        config) we fall back to the default chat loop — the no-confabulation
        guard still protects the turn so a fake "done" never reaches the
        operator.

        Ported from elite.py _loop_for_kind (lines 742-776) — same logic,
        same cache, same fail-soft contract.
        """
        if not is_work_kind(kind):
            return self._agent_loop, self.model
        pair = resolve_work_model(kind, **self._provider_options)
        if pair is None:
            return self._agent_loop, self.model
        provider, model = pair
        # Same provider+model as the chat brain → reuse the existing loop.
        if model == self.model:
            return self._agent_loop, self.model
        cached = self._work_loops.get(pair)
        if cached is not None:
            return cached, model
        try:
            from hydra.providers import make_client

            client, _cfg = make_client(provider, **self._provider_options)
            work_loop = AgentLoop(client, model=model, system_prompt=self.system_prompt)
        except Exception:
            # Executor unavailable — keep the chat loop; the guard still applies.
            return self._agent_loop, self.model
        self._work_loops[pair] = work_loop
        return work_loop, model

    def _run_agent_loop_sync(self, user_text: str, intake_kind: str) -> LoopResult:
        """Route to the correct loop for this intake kind, then run it.

        WORK turns (steering/collab) execute on the tool-capable work executor
        (cloud-planner) resolved by _route_for_kind.  CONVO turns stay on the
        chat loop.  Fail-soft: if the work executor is unavailable,
        _route_for_kind returns the chat loop so the turn still runs (guarded
        against confabulation by work_executor.guard_work_turn).

        The work loop receives the same tools list as the chat loop — the model
        decides whether to call them; we never restrict the executor's toolkit.
        """
        agent_loop, active_model = self._route_for_kind(intake_kind)
        # Update _active_model so the stat bar shows the ACTUAL executor for
        # this turn (cloud-planner for work turns, chat model default otherwise).
        self._active_model = active_model
        # Also track _active_provider so the banner/stat-bar can show the right
        # provider during a work turn.  Re-resolve is cheap (pure dict lookup).
        if active_model != self.model:
            _pair = resolve_work_model(intake_kind, **self._provider_options)
            self._active_provider = _pair[0] if _pair else self._provider_name
        else:
            self._active_provider = self._provider_name
        initial = list(self._chat_messages)
        result = agent_loop.run(
            user_text,
            tools=self.tools,
            max_iterations=self._max_iterations,
            max_tokens=2048,
            temperature=0.0 if intake_kind != CONVO else 0.5,
            timeout=self._timeout,
            initial_messages=initial,
            on_step=self._on_loop_step,
        )

        # NO-CONFABULATION GUARD (ported from elite.py:917-957). This was MISSING
        # on the live TUI path — a work turn could narrate "I connected to the server
        # and ran the audit" with ZERO tool calls and the lie reached the operator.
        # Now: cap runaway output, then on a WORK turn that CLAIMED an action with
        # no tool call, force ONE re-prompt to actually call the tool or admit it
        # wasn't done. Convo turns pass straight through (guard exempts non-work).
        final = result.final_response or ""
        runaway = detect_runaway(final, max_tokens=2048)
        if runaway is not None:
            final = runaway.capped_text

        def _rerun_forcing_tools(force: bool) -> tuple[str, int]:
            forced = list(initial)
            forced.append({
                "role": "system",
                "content": (
                    "NO-CONFABULATION CHECK — your previous reply CLAIMED you "
                    "performed an action but you made ZERO tool calls, so it did "
                    "NOT actually happen. You MUST now either (a) CALL the tool "
                    "to really do it, or (b) state plainly that you have NOT done "
                    "it yet. Do NOT claim success again without calling a tool."
                ),
            })
            r2 = agent_loop.run(
                user_text,
                tools=self.tools,
                max_iterations=self._max_iterations,
                max_tokens=2048,
                temperature=0.0 if intake_kind != CONVO else 0.5,
                timeout=self._timeout,
                initial_messages=forced,
                on_step=self._on_loop_step,
            )
            return (r2.final_response or "", r2.tool_calls_made)

        outcome = guard_work_turn(
            kind=intake_kind,
            final_text=final,
            tool_calls_made=result.tool_calls_made,
            rerun=_rerun_forcing_tools,
            native_execution_receipts=getattr(result, "native_execution_receipts", ()),
        )
        result.final_response = outcome.text
        return result

    # ── Loop step callback (runs in worker thread) ───────────────────────

    def _on_loop_step(self, step: LoopStep) -> None:
        """AgentLoop step callback. Runs in worker thread — must marshal
        all UI writes to the main thread via call_from_thread."""
        if step.kind == "assistant":
            # The finished turn is posted once, as the Hydra line.
            return

        if step.kind != "tool_result":
            return

        self._stat_tools += 1
        self._tools_used_this_turn += 1
        self.call_from_thread(self._update_stat_bar)

        tool_name = step.tool_name or "unknown"
        icon = _TOOL_ICONS.get(tool_name, "🔧")
        duration_str = ""
        if isinstance(step.tool_duration_ms, int):
            duration_str = f" [dim]({step.tool_duration_ms / 1000:.1f}s)[/dim]"
        summary = escape_markup(_tool_summary(tool_name, step.tool_arguments, step.content))
        tool_name = escape_markup(tool_name)
        if step.tool_error:
            markup = (
                f"  [red]✗[/red] {icon} [bold]{tool_name}[/bold] "
                f"[dim]›[/dim] [red]{escape_markup(str(step.tool_error))}[/red]{duration_str}"
            )
        else:
            markup = (
                f"  [green]✓[/green] {icon} [bold]{tool_name}[/bold] "
                f"[dim]›[/dim] [dim]{summary}[/dim]{duration_str}"
            )
        self.call_from_thread(self._post_log, markup)

    # ── Message handlers (main thread) ───────────────────────────────────

    def _handle_turn_done(self, final_response: str) -> None:
        """Runs on the UI event loop after AgentLoop returns."""
        self._turn_in_flight = False
        self._stat_live = False
        # Dragon seam: thinking -> idle. Banner eyes re-open.
        self._set_dragon_idle()
        self._stat_iterations += 1
        final = final_response.strip()
        if final:
            self._stat_tokens_chars += len(final)
        self._update_stat_bar()
        elapsed = time.monotonic() - self._turn_start
        # Only show turn-complete chrome when the agent actually worked
        # (i.e. fired at least one tool). Pure chat turns stay clean.
        if self._tools_used_this_turn > 0:
            self._post_log(
                f"  [bright_magenta]●[/bright_magenta] [dim]turn complete in {elapsed:.1f}s "
                f"· {self._tools_used_this_turn} tool calls[/dim]"
            )
        if final:
            self._post_chat_line("hydra", final)
            self._chat_messages.append({"role": "user", "content": self._last_user_text()})
            self._chat_messages.append({"role": "assistant", "content": final})
            if self._on_persist is not None:
                try:
                    self._on_persist(self._last_user_text(), final)
                except Exception:
                    pass

    def _handle_turn_error(self, detail: str) -> None:
        self._turn_in_flight = False
        self._stat_live = False
        # Dragon seam: thinking -> idle on error path too.
        self._set_dragon_idle()
        self._update_stat_bar()
        self._post_log(f"[red]✗ turn error:[/red] {escape_markup(detail)}")
        self._post_chat_line("system", f"⚠ {detail[:160]}")

    # ── Utilities ────────────────────────────────────────────────────────

    def _post_log(self, markup: str) -> None:
        """Write a runtime/tool/system line into the chat scrollback.

        Tool calls and agent-loop chrome now share the chat stream so the
        operator sees one conversation thread, not a separate panel.
        """
        try:
            self.query_one("#chat-stream", RichLog).write(markup)
        except (NoMatches, ScreenStackError):
            pass

    def _render_banner(self) -> Text:
        """Render the header banner for the current dragon frame.

        Always shows BOTH the chat model and the work model so the operator
        can never look up and see only the chat model at rest.

        Format (idle):     chat:<chat>  ·  work:<work>
        Format (work active):  chat:<chat>  ·  ⚙ work:<work>
        Fail-soft (no work):   <active>
        """
        if self._work_model and self._work_model != self.model:
            work_active = (self._active_model == self._work_model)
            work_part = (
                f"⚙ work:{self._work_model}"
                if work_active
                else f"work:{self._work_model}"
            )
            model_label = f"chat:{self.model}  ·  {work_part}"
        else:
            # Fail-soft: no work model resolved, or work model same as chat.
            model_label = self._active_model
        # Thinking mode shifts the frame index so the dragon's eyes look
        # closed/narrowed — a distinct visual from idle. The shift keeps the
        # ambient cycle alive (no fully static frame) without needing a
        # second set of glyph art.
        effective_frame = self._dragon_frame
        if self._dragon_mode == "thinking":
            effective_frame = (self._dragon_frame + 2) % len(_DRAGON_FRAMES)
        return _build_neon_banner(
            model_label=model_label,
            status_label=f"📡 {self._provider_name}  ·  🟢 online",
            dragon_frame=effective_frame,
        )

    # ── Dragon mode seam (idle ↔ thinking ↔ off) ─────────────────────────
    #
    # Three states drive the dragon's visual cadence:
    # - "idle"     — ambient cycle, eyes open. Default resting state.
    # - "thinking" — frame shifted so the eyes look closed/narrowed. Wired
    #                to the turn start hook below.
    # - "off"      — tick is a no-op. Wired to focus loss so the 350ms
    #                timer stops burning CPU while the operator is elsewhere.
    #
    # All setters are idempotent — safe to call from focus events.

    def _set_dragon_thinking(self) -> None:
        if self._dragon_mode == "thinking":
            return
        self._dragon_mode = "thinking"

    def _set_dragon_idle(self) -> None:
        if self._dragon_mode == "idle":
            return
        self._dragon_mode = "idle"

    def _set_dragon_off(self) -> None:
        if self._dragon_mode == "off":
            return
        self._dragon_mode = "off"

    def on_unfocus(self) -> None:  # noqa: D401
        """Pause the dragon tick while the terminal is unfocused — saves CPU
        and battery when the operator switches windows."""
        self._set_dragon_off()

    def on_focus(self) -> None:  # noqa: D401
        """Resume the dragon tick when focus returns. If a turn is in flight
        (the operator Alt-Tab'd mid-turn), pick up where we were: thinking
        eyes, not idle eyes."""
        if self._turn_in_flight:
            self._set_dragon_thinking()
        else:
            self._set_dragon_idle()

    def _tick_dragon(self) -> None:
        """Advance dragon animation by one frame and repaint the header.

        No-op when the dragon is off (focus lost) — the 350ms tick stops
        burning CPU while the operator is elsewhere. The set_interval stays
        registered; only the body of the tick short-circuits.
        """
        if self._dragon_mode == "off":
            return
        self._dragon_frame = (self._dragon_frame + 1) % len(_DRAGON_FRAMES)
        try:
            self.query_one("#header-band", Static).update(self._render_banner())
        except (NoMatches, ScreenStackError):
            pass

    def _render_stat_bar(self) -> Text:
        """Build the renderable for the bottom stat/key bar."""
        tok_approx = ""
        if self._stat_tokens_chars > 0:
            t = self._stat_tokens_chars // 4
            tok_approx = f"~{t/1000:.1f}k" if t >= 1000 else f"~{t}"
        # Show the model ACTUALLY running this turn.  For work turns
        # (steering/collab) _active_model is the work executor; for chat turns it
        # equals self.model.  A "⚙ work" prefix makes the switch obvious.
        is_work_turn = self._active_model != self.model
        display_model = (
            f"⚙ work:{self._active_model}" if is_work_turn else self._active_model
        )
        return _build_stat_bar(
            tokens=tok_approx,
            iterations=self._stat_iterations,
            tools=self._stat_tools,
            model=display_model,
            provider=self._provider_name,
            mode=self._operator_mode(),
            live=self._stat_live,
        )

    def _render_hint_bar(self, draft: str = "") -> Text:
        """Build the context-aware bottom hint strip."""
        return _build_hint_bar(
            draft=draft,
            live=self._stat_live,
            awaiting_code=self._awaiting_yolo_code,
            has_plan=self._plan_visible and bool(self._plan_steps),
        )

    def _update_hint_bar(self, draft: str | None = None) -> None:
        if draft is None:
            try:
                draft = self.query_one("#operator-input", ChatInput).text
            except (NoMatches, ScreenStackError):
                draft = ""
        try:
            self.query_one("#hint-bar", Static).update(self._render_hint_bar(draft))
        except (NoMatches, ScreenStackError):
            pass

    def set_plan_steps(self, steps: list[tuple[str, str]], *, visible: bool = True) -> None:
        """Update the live bottom plan checklist strip."""
        self._plan_steps = list(steps)
        self._plan_visible = bool(visible and self._plan_steps)
        try:
            bar = self.query_one("#plan-bar", Static)
            if self._plan_visible:
                bar.update(_build_plan_bar(self._plan_steps))
                bar.add_class("visible")
            else:
                bar.update("")
                bar.remove_class("visible")
        except (NoMatches, ScreenStackError):
            pass
        self._update_hint_bar()

    def _handle_plan_command(self, text: str) -> None:
        """Handle /plan [add <step> | done <n> | clear] for the bottom plan strip."""
        parts = text.strip().split(maxsplit=2)
        if len(parts) == 1:
            if not self._plan_steps:
                self._post_log(
                    "[dim]plan empty — use /plan add <step>, /plan done <n>, or /plan clear[/dim]"
                )
                return
            self.set_plan_steps(self._plan_steps, visible=not self._plan_visible)
            return
        sub = parts[1].lower()
        arg = parts[2].strip() if len(parts) > 2 else ""
        if sub == "clear":
            self.set_plan_steps([], visible=False)
            self._post_log("[dim]plan cleared[/dim]")
        elif sub == "add" and arg:
            status = "active" if not any(s == "active" for s, _ in self._plan_steps) else "pending"
            self.set_plan_steps(self._plan_steps + [(status, arg)], visible=True)
        elif sub == "done" and arg.isdigit():
            idx = int(arg) - 1
            if 0 <= idx < len(self._plan_steps):
                updated = list(self._plan_steps)
                updated[idx] = ("done", updated[idx][1])
                for i, (st, title) in enumerate(updated):
                    if st == "pending":
                        updated[i] = ("active", title)
                        break
                self.set_plan_steps(updated, visible=True)
        else:
            self._post_log("[yellow]usage: /plan [add <step> | done <n> | clear][/yellow]")

    def on_text_area_changed(self, event: TextArea.Changed) -> None:
        """Keep the bottom hint bar live-synced with whatever the operator types."""
        if getattr(event.text_area, "id", None) == "operator-input":
            self._update_hint_bar(event.text_area.text)

    def _update_stat_bar(self) -> None:
        try:
            self.query_one("#stat-bar", Static).update(self._render_stat_bar())
        except (NoMatches, ScreenStackError):
            pass
        self._update_hint_bar()

    def _post_chat_line(self, role: str, content: str) -> None:
        """Write a user/hydra/system turn into the single chat scrollback."""
        tag = {
            "user":   "[bold #00e5ff]\\[User][/bold #00e5ff]",
            "hydra":  "[bold #ff45a0]\\[HYDRA][/bold #ff45a0]",
            "system": "[bold #ffd966]\\[SYS][/bold #ffd966]",
        }.get(role, f"\\[{role}]")
        # Preserve multi-line content — chat-stream wraps natively.
        # Typed text, model replies and errors are shown as written, not as markup.
        line = f"{tag} » {escape_markup(content)}"
        self._chat_lines.append((role, content))
        try:
            self.query_one("#chat-stream", RichLog).write(line)
        except (NoMatches, ScreenStackError):
            pass

    def _last_user_text(self) -> str:
        for role, content in reversed(self._chat_lines):
            if role == "user":
                return content
        return ""

    def set_root(self, requested: str) -> str:
        """Rescope filesystem tools and rebuild the agent loop."""
        if not str(requested or "").strip():
            return f"current root: {self.workspace_root}"
        path = Path(requested).expanduser().resolve()
        if not path.is_dir():
            return f"workspace root is not a directory: {path}"
        self.workspace_root = path
        if self._rebind_tools is not None:
            self.tools = list(self._rebind_tools(path))
        self.system_prompt = _augment_system_prompt(
            self._base_prompt,
            workspace_root=path,
            tool_names=[tool.name for tool in self.tools],
            model=self.model,
        )
        self._agent_loop = AgentLoop(self.client, model=self.model, system_prompt=self.system_prompt)
        return f"workspace root changed to: {path}"

    def set_profile(self, name: str) -> str:
        """Switch the chat profile when the launcher supplied a callback."""
        if self._switch_profile is None:
            return f"profile {name} is unavailable in this session"
        try:
            client, cfg, model, note = self._switch_profile(name)
        except Exception as exc:  # noqa: BLE001 - the operator sees the provider error
            return f"profile error: {exc}"
        model = str(model or "").strip()
        if not model:
            return f"no model resolved for profile {name}"
        self.client = client
        self.cfg = cfg
        self.model = model
        self._provider_name = getattr(cfg, "name", "") or name
        self._agent_loop = AgentLoop(self.client, model=model, system_prompt=self.system_prompt)
        return str(note or f"chat profile changed to: {name}")

    def _handle_public_command(self, text: str) -> bool:
        head = text.split()[0].lower()
        if head == "/root":
            requested = text.split(maxsplit=1)[1] if len(text.split(maxsplit=1)) > 1 else ""
            self._post_log(escape_markup(self.set_root(requested)))
            return True
        if head in {"/cloud", "/local"}:
            self._post_log(escape_markup(self.set_profile(head[1:])))
            return True
        if head in {"/audit", "/capabilities"}:
            self._post_log(self._python_surface(head[1:], text))
            return True
        captured = self._capture_command(text)
        if captured is None:
            return False
        if captured:
            self._post_log(captured)
        return True

    def _capture_command(self, text: str) -> str | None:
        if self._on_command is None:
            return None
        import contextlib
        import io

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            handled = bool(self._on_command(text))
        if not handled:
            return None
        return buf.getvalue().strip()

    def _python_surface(self, name: str, text: str) -> str:
        if name == "audit":
            from hydra.audit import run_audit

            requested = text.split(maxsplit=1)[1] if len(text.split(maxsplit=1)) > 1 else str(self.workspace_root)
            try:
                result = run_audit(requested, root=self.workspace_root)
            except Exception as exc:  # noqa: BLE001
                return f"audit error: {exc}"
            return result.report or f"audit status: {result.status}"
        try:
            from hydra.capability_cards import load_cards, render_card_list
            from hydra.cli.cmd_chat import REPO_ROOT

            cards = load_cards(REPO_ROOT / ".hydraAgent" / "capabilities")
            return render_card_list(cards)
        except Exception as exc:  # noqa: BLE001
            return (
                "capabilities: the Go helper is not shipped with this install. "
                f"Python catalog: {exc}"
            )

    def _apply_layout(self) -> None:
        compact = self.size.height < 30
        if compact:
            self.add_class("compact")
        else:
            self.remove_class("compact")
        try:
            header = self.query_one("#header-band", Static)
            if compact:
                header.update(f"HYDRA · {self.model} · {self._provider_name}")
            else:
                header.update(self._render_banner())
        except (NoMatches, ScreenStackError):
            pass
        if self._follow_chat:
            try:
                self.query_one("#chat-stream", RichLog).scroll_end(animate=False)
            except (NoMatches, ScreenStackError, AttributeError):
                pass

    def on_resize(self, event) -> None:
        self._apply_layout()

    def _install_approval_prompt(self) -> None:
        import threading

        from hydra.policy import set_ui_approval
        from gateways.tui.approval_modal import ApprovalModal

        def ask(summary: str) -> str:
            if self._approve_always:
                return "y"
            done = threading.Event()
            box = {"value": "n"}

            def show() -> None:
                def finish(value: str | None) -> None:
                    box["value"] = value or "n"
                    done.set()

                self.push_screen(ApprovalModal(summary), finish)

            self.call_from_thread(show)
            if not done.wait(600):
                return "n"
            if box["value"] == "always":
                self._approve_always = True
                return "y"
            return box["value"]

        set_ui_approval(ask)
        self._approval_installed = True

    def _show_help(self) -> None:
        self._post_log(
            "\n[bold cyan]Slash commands[/bold cyan]\n"
            "  [bright_cyan]/help[/bright_cyan]          show this help\n"
            "  [bright_cyan]/live QUESTION[/bright_cyan]  web search with citations\n"
            "  [bright_cyan]/root PATH[/bright_cyan]      change the workspace tools can see\n"
            "  [bright_cyan]/cloud[/bright_cyan] · [bright_cyan]/local[/bright_cyan]   switch chat profile\n"
            "  [bright_cyan]/skills[/bright_cyan] · [bright_cyan]/runtime[/bright_cyan] · [bright_cyan]/providers[/bright_cyan]\n"
            "  [dim]HYDRA_REFLEX=1[/dim] runs a typed decision before the next model loop\n"
            "  [bright_cyan]/clear[/bright_cyan]         clear the runtime stream\n"
            "  [bright_cyan]/audit[/bright_cyan]         Python directory audit (no Go helper)\n"
            "  [bright_cyan]/capabilities[/bright_cyan]  Python capability catalog\n"
            "  [bright_cyan]/restart[/bright_cyan]       relaunch HYDRA (picks up new code)\n"
            "  [bright_cyan]/yolo[/bright_cyan]          unlock full authority (after /mfa setup)\n"
            "  [bright_cyan]/mfa setup[/bright_cyan]     print Google Authenticator QR/URI\n"
            "  [bright_cyan]/lock[/bright_cyan]          leave yolo · [bright_cyan]/mode[/bright_cyan] show mode\n"
            "  [bright_cyan]/exit[/bright_cyan] · [bright_cyan]/quit[/bright_cyan] · [bright_cyan]/stop[/bright_cyan]   leave\n"
            "  [dim]Ctrl+C[/dim] quit · [dim]Ctrl+L[/dim] clear runtime"
        )

    def _cmd_live(self, text: str) -> None:
        """Show citations, then feed them into the next reasoning turn."""
        query = text.split(maxsplit=1)[1].strip() if len(text.split(maxsplit=1)) > 1 else ""
        if not query:
            self._post_log("[yellow]usage: /live <question>[/yellow]")
            return
        from hydra.live_research import LiveResearchError, research

        try:
            packet = research(query)
        except LiveResearchError as exc:
            self._post_log(f"[red]{escape_markup(str(exc))}[/red]")
            return
        self._post_log(escape_markup(packet["reasoning_context"]))
        self._submit_turn(
            "Use these live research sources when you answer. Cite them.\n\n"
            + packet["reasoning_context"]
            + "\n\nQuestion: "
            + query
        )

    def _show_go(self, op: str) -> None:
        from hydra.go_bridge import GoBridge
        self._post_log(f"[dim]🔍 calling Go: {op}…[/dim]")

        def _go_call() -> dict:
            return getattr(GoBridge(), op)()

        async def _drive() -> None:
            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(None, _go_call)
            preview = json.dumps(result, indent=2)
            if len(preview) > 1800:
                preview = preview[:1800] + "\n…(truncated)…"
            self._post_log(f"[bold cyan]Go {op}:[/bold cyan]\n[dim]{preview}[/dim]")

        self.run_worker(_drive(), exclusive=False, name=f"go-{op}")

    def _do_restart(self) -> None:
        """Handle the /restart slash command.

        Writes a brief confirmation line, sets ``_restart_requested``, then
        calls ``self.exit()`` so Textual cleanly restores the terminal.
        The CALLER (launcher) must call ``app.maybe_reexec()`` after ``run()``
        returns — never exec from inside the live Textual loop.
        """
        self._post_log(
            "[bold #00ff66]↻ restarting HYDRA…[/bold #00ff66]  "
            "[dim](picking up new code)[/dim]"
        )
        self._restart_requested = True
        self.exit(0)

    def maybe_reexec(self) -> None:
        """Re-exec the process if /restart was requested.

        Call this immediately AFTER ``app.run()`` returns (terminal is
        restored at that point).  No-op when ``_restart_requested`` is False.
        """
        if self._restart_requested:
            _reexec_hydra()

    # ── Operator auth (TOTP yolo) ─────────────────────────────────────────

    def _operator_mode(self) -> str:
        """Real auth mode for the stat bar (operator | iteration | yolo)."""
        try:
            return self._auth.status().mode
        except OperatorAuthError:
            return "operator"

    def _set_code_prompt(self, on: bool) -> None:
        """Toggle the input into masked 'enter your code' mode."""
        self._awaiting_yolo_code = on
        try:
            chat = self.query_one("#operator-input", ChatInput)
            code = self.query_one("#code-input", Input)
            chat.display = not on
            code.display = on
            code.value = ""
            (code if on else chat).focus()
        except (NoMatches, ScreenStackError):
            pass
        try:
            label = "HYDRA \\[code] »" if on else f"HYDRA \\[{self.operator_label}] »"
            self.query_one("#input-prompt", Static).update(label)
        except (NoMatches, ScreenStackError):
            pass

    def _handle_auth(self, cmd) -> None:
        if cmd.kind == "status":
            status = self._auth.status()
            if status.yolo_active:
                mins = max(1, int((status.expires_in_seconds or 0) / 60))
                self._post_log(
                    f"[bold green]🔓 Mode: yolo[/bold green] [dim]· local+network authority · ~{mins} min left[/dim]"
                )
            else:
                self._post_log(f"[bold cyan]Mode:[/bold cyan] {status.mode}")
            return
        if cmd.kind == "lock":
            self._auth.lock()
            self._set_code_prompt(False)
            self._post_log("[green]🔒 Mode set to operator.[/green]")
            self._update_stat_bar()
            return
        if cmd.kind == "iteration":
            self._auth.set_mode("iteration")
            self._post_log("[green]Mode set to iteration.[/green]")
            self._update_stat_bar()
            return
        if cmd.kind == "setup":
            self._do_mfa_setup(cmd.force)
            return
        if cmd.kind == "prompt_code":
            if not self._auth.secret_path.exists():
                self._post_log(
                    "[yellow]Yolo needs an authenticator.[/yellow] Run [bright_cyan]/mfa setup[/bright_cyan] first."
                )
                return
            self._set_code_prompt(True)
            self._post_log(
                "[bright_cyan]🔐 Enter your Google Authenticator code[/bright_cyan] "
                "[dim](6 digits, or /cancel)[/dim]"
            )
            return
        if cmd.kind == "cancel":
            self._set_code_prompt(False)
            self._post_log("[dim]yolo unlock cancelled[/dim]")
            return
        if cmd.kind == "invalid_code":
            # Stay in the prompt — don't consume garbage as a failed code.
            self._post_log("[yellow]Need a 6-digit code.[/yellow] [dim]Try again or /cancel[/dim]")
            return
        if cmd.kind in {"unlock", "consume_code"}:
            self._set_code_prompt(False)
            try:
                status = self._auth.unlock_yolo(cmd.code or "")
            except OperatorAuthError as exc:
                self._post_log(f"[red]✗ Yolo unlock failed:[/red] {exc}")
                return
            mins = max(1, int((status.expires_in_seconds or 0) / 60))
            self._post_log(
                f"[bold green]🔓 Yolo unlocked[/bold green] "
                f"[dim]· local + network authority for ~{mins} min[/dim]"
            )
            self._update_stat_bar()
            return

    def _do_mfa_setup(self, force: bool) -> None:
        try:
            setup = self._auth.setup_totp(force=force)
        except OperatorAuthError as exc:
            self._post_log(f"[red]✗ MFA setup failed:[/red] {exc}")
            return
        self._post_log("[bold cyan]Google Authenticator setup[/bold cyan]")
        qr = render_qr_ascii(setup.provisioning_uri)
        if qr:
            self._post_log(f"[dim]{qr}[/dim]")
        else:
            self._post_log("[yellow]Install the optional 'qrcode' package to render a scannable QR.[/yellow]")
        self._post_log(f"[dim]Secret file:[/dim] {setup.secret_path}")
        self._post_log(f"[dim]Manual URI:[/dim] {setup.provisioning_uri}")

    # ── Actions ──────────────────────────────────────────────────────────

    def action_clear_runtime(self) -> None:
        try:
            self.query_one("#chat-stream", RichLog).clear()
            self._chat_lines.clear()
            self._post_log("[dim]— cleared —[/dim]")
        except (NoMatches, ScreenStackError):
            pass

    # ── Scroll-follow ────────────────────────────────────────────────────
    #
    # The chat RichLog has `auto_scroll=True`. Without explicit state, every
    # new write snaps the view back to the bottom — manual scroll-up is
    # silently overridden, so the operator can never read older turns while
    # the agent is producing new ones. The fix is the follow/unfollow state
    # below: any scroll-up detaches; any scroll-down to the bottom (or the
    # explicit `ctrl+end` binding) reattaches. See tests in
    # hydra/test_tui_scroll_follow.py.

    def _detach_from_follow(self) -> None:
        """Stop auto-scrolling on new writes. Operator wants to read older
        turns while the agent keeps streaming. Safe to call repeatedly;
        safe to call before the screen is mounted (state-only)."""
        if self._follow_chat is False:
            return
        self._follow_chat = False
        try:
            self.query_one("#chat-stream", RichLog).auto_scroll = False
        except (NoMatches, ScreenStackError):
            # Pre-mount or post-unmount — state is enough; the widget will
            # pick up auto_scroll=False when it next writes.
            pass

    def _attach_follow(self) -> None:
        """Resume auto-scrolling on new writes. Safe pre/post mount."""
        if self._follow_chat is True:
            return
        self._follow_chat = True
        try:
            self.query_one("#chat-stream", RichLog).auto_scroll = True
        except (NoMatches, ScreenStackError):
            pass

    def _follow_indicator(self) -> str:
        """Return a short visible marker when the operator has detached from
        auto-follow, so they can see why the chat stopped moving. Empty
        string when following — the chat's own movement is the signal."""
        if self._follow_chat:
            return ""
        return "  [bright_yellow]⤴ follow:off — Ctrl+End to resume[/bright_yellow]"

    def action_scroll_runtime_up(self) -> None:
        try:
            self.query_one("#chat-stream", RichLog).scroll_page_up()
        except (NoMatches, ScreenStackError):
            pass
        self._detach_from_follow()

    def action_scroll_runtime_down(self) -> None:
        try:
            chat = self.query_one("#chat-stream", RichLog)
            chat.scroll_page_down()
            # If a page-down reached the very bottom, reattach. Textual's
            # RichLog exposes `scroll_offset.y`; the bottom is
            # `max_scroll_y`. Without probing the widget (which can race with
            # the layout pass) we just reattach when the offset reaches the
            # bottom via the explicit binding `action_attach_follow`.
            try:
                if chat.scroll_offset.y >= chat.max_scroll_y:
                    self._attach_follow()
            except (AttributeError, TypeError):
                # Older textual / different RichLog API — best-effort, fall
                # through. The explicit binding still works.
                pass
        except (NoMatches, ScreenStackError):
            pass

    def action_scroll_up(self) -> None:
        try:
            chat = self.query_one("#chat-stream", RichLog)
            # Scroll up by 5 lines
            chat.scroll_relative(y=-5)
        except (NoMatches, ScreenStackError):
            pass
        self._detach_from_follow()

    def action_scroll_down(self) -> None:
        try:
            chat = self.query_one("#chat-stream", RichLog)
            # Scroll down by 5 lines
            chat.scroll_relative(y=5)
            try:
                if chat.scroll_offset.y >= chat.max_scroll_y:
                    self._attach_follow()
            except (AttributeError, TypeError):
                pass
        except (NoMatches, ScreenStackError):
            pass

    def action_attach_follow(self) -> None:
        """Explicit reattach — `ctrl+end`. Always works, regardless of
        whether the scroll-down happened to land at the bottom."""
        self._attach_follow()
        try:
            self.query_one("#chat-stream", RichLog).scroll_end(animate=False)
        except (NoMatches, ScreenStackError, AttributeError):
            pass

    async def on_mouse_scroll_down(self, event) -> None:  # noqa: ANN001
        """Handle mouse wheel scroll-down in chat area (textual 8.2.7+)."""
        try:
            chat = self.query_one("#chat-stream", RichLog)
            chat.scroll_relative(y=3)
            try:
                if chat.scroll_offset.y >= chat.max_scroll_y:
                    self._attach_follow()
            except (AttributeError, TypeError):
                pass
        except (NoMatches, ScreenStackError):
            pass

    async def on_mouse_scroll_up(self, event) -> None:  # noqa: ANN001
        """Handle mouse wheel scroll-up in chat area (textual 8.2.7+)."""
        try:
            chat = self.query_one("#chat-stream", RichLog)
            chat.scroll_relative(y=-3)
        except (NoMatches, ScreenStackError):
            pass
        self._detach_from_follow()
