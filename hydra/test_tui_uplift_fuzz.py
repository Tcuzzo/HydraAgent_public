"""Headless Textual Pilot fuzz & contract tests for the uplifted HydraAgent TUI.

Verifies:
- Real context-aware bottom hint bar (#hint-bar) across idle, slash-prefix,
  running, and YOLO-code states.
- Live bottom plan checklist bar (#plan-bar) via set_plan_steps and /plan commands.
- Tab slash-command autocomplete & cycling in ChatInput.
- Up/Down single-line command history cycling with draft preservation.
- Multi-viewport layout & rapid keystroke fuzzing with zero crashes.
"""
from __future__ import annotations

import asyncio
import random
from types import SimpleNamespace

import pytest
from textual.widgets import Static

from gateways.tui.hydra_app import ChatInput, HydraApp, _build_hint_bar, _match_slash_hints


def _make_app() -> HydraApp:
    tools = [SimpleNamespace(name=n) for n in ("shell", "read_file", "apply_patch", "memory_search")]
    return HydraApp(
        client=SimpleNamespace(),
        model="local-coder-30b",
        cfg=SimpleNamespace(name="ollama-local"),
        system_prompt="HydraAgent TUI fuzz test",
        tools=tools,
    )


def _run(coro):
    return asyncio.run(coro)


@pytest.mark.parametrize("size", [(80, 24), (100, 30), (128, 34), (160, 44)])
def test_tui_uplift_renders_all_viewports(size: tuple[int, int]) -> None:
    async def _go():
        app = _make_app()
        async with app.run_test(size=size) as pilot:
            await pilot.pause(0.1)
            hint_text = str(app.query_one("#hint-bar", Static).render())
            stat_text = str(app.query_one("#stat-bar", Static).render())
            assert "Enter" in hint_text
            assert "Tab" in hint_text
            assert "/plan" in hint_text
            assert "local-coder-30b" in stat_text

    _run(_go())


def test_bottom_hint_bar_adapts_live_and_tab_autocompletes() -> None:
    async def _go():
        app = _make_app()
        async with app.run_test(size=(128, 34)) as pilot:
            await pilot.pause(0.1)
            box = app.query_one("#operator-input", ChatInput)
            box.text = "/pl"
            await pilot.pause(0.05)
            hint_text = str(app.query_one("#hint-bar", Static).render())
            assert "/plan" in hint_text
            assert "Tab" in hint_text

            await pilot.press("tab")
            await pilot.pause(0.05)
            assert box.text == "/plan"

            # Cycling multiple matches with /c -> /clear, /capabilities, /cloud
            box.text = "/c"
            await pilot.pause(0.05)
            seen = []
            for _ in range(3):
                await pilot.press("tab")
                await pilot.pause(0.02)
                seen.append(box.text)
            assert "/clear" in seen
            assert "/capabilities" in seen
            assert "/cloud" in seen

    _run(_go())


def test_plan_bar_commands_and_history_cycling() -> None:
    async def _go():
        app = _make_app()
        async with app.run_test(size=(128, 34)) as pilot:
            await pilot.pause(0.1)
            plan_bar = app.query_one("#plan-bar", Static)
            assert not plan_bar.has_class("visible")

            box = app.query_one("#operator-input", ChatInput)
            box.text = "/plan add Inspect repo seam"
            await pilot.press("enter")
            await pilot.pause(0.05)
            assert plan_bar.has_class("visible")
            assert "Inspect repo seam" in str(plan_bar.render())

            box.text = "/plan add Run sniper tests"
            await pilot.press("enter")
            await pilot.pause(0.05)
            assert "PLAN (0/2)" in str(plan_bar.render())

            box.text = "/plan done 1"
            await pilot.press("enter")
            await pilot.pause(0.05)
            assert "PLAN (1/2)" in str(plan_bar.render())

            # Up/Down history cycling restores submitted commands and draft
            box.text = "draft text"
            await pilot.press("up")
            await pilot.pause(0.02)
            assert box.text == "/plan done 1"
            await pilot.press("up")
            await pilot.pause(0.02)
            assert box.text == "/plan add Run sniper tests"
            await pilot.press("down")
            await pilot.pause(0.02)
            assert box.text == "/plan done 1"
            await pilot.press("down")
            await pilot.pause(0.02)
            assert box.text == "draft text"

            # Toggle hide & clear
            box.text = "/plan"
            await pilot.press("enter")
            await pilot.pause(0.05)
            assert not plan_bar.has_class("visible")

            box.text = "/plan clear"
            await pilot.press("enter")
            await pilot.pause(0.05)
            assert app._plan_steps == []

    _run(_go())


def test_tui_rapid_fuzz_20_seeds() -> None:
    async def _go():
        app = _make_app()
        rng = random.Random(20270102)
        inputs = ["/p", "/a", "/s", "/c", "/h", "/r", "/l", "hello", "/plan", "/plan clear", ""]
        async with app.run_test(size=(120, 32)) as pilot:
            await pilot.pause(0.1)
            box = app.query_one("#operator-input", ChatInput)
            for _ in range(20):
                sample = rng.choice(inputs)
                box.text = sample
                await pilot.pause(0.01)
                if sample.startswith("/") and rng.random() < 0.5:
                    await pilot.press("tab")
                if rng.random() < 0.3:
                    await pilot.press("up")
                if rng.random() < 0.3:
                    await pilot.press("down")
            # App stays responsive and hint bar renders cleanly
            assert len(str(app.query_one("#hint-bar", Static).render())) > 10

    _run(_go())


def test_hint_bar_states_pure() -> None:
    assert "6-digit code" in str(
        _build_hint_bar(draft="", live=False, awaiting_code=True, has_plan=False)
    )
    assert "working" in str(
        _build_hint_bar(draft="", live=True, awaiting_code=False, has_plan=False)
    )
    assert "hide plan" in str(
        _build_hint_bar(draft="", live=False, awaiting_code=False, has_plan=True)
    )
    assert _match_slash_hints("/pl")[0][0] == "/plan"
    assert _match_slash_hints("not-a-slash") == []
