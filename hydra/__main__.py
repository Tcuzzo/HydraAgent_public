"""hydra — operator CLI entrypoint.

`python3 -m hydra <subcommand>` ties the proven runtime together into
one daily-driver command:

  ask <prompt>     run the agent loop with the default tool set
  chat             interactive prompt loop around `ask`
  tools            list the default tools the agent loop is wired with
  providers        list configured LLM providers
  status           plain-English live status for the repo, self-audit, skills and providers
  wiki             initialize and render Hydra wiki memory
  audit <target>   deterministic read-only runtime audit for a directory
  locate <query>   deterministic filename/directory search under a root
  local-memory     import local durable memory context for chat
  remember         append a sourced durable lesson to local memory
  capability-score     score capability from promoted evidence
  competitive-score compare Hydra against current agent runtime patterns
  domain-pack      print domain playbooks for specialized agent work
  task-eval        score real operator task scenarios
  trace-bundle     write a compact evidence bundle for review
  models           list models the resolved provider exposes
                   (only meaningful for ollama; cloud hosts don't ship
                   the `/api/tags` surface)
  setup            write local/cloud/Codex config outside the repo
  roles            show planner/doer/auditor model routing
  telegram         check Telegram Bot API reachability
  execute          planner -> doer -> auditor-gated mission loop
  ops              preview infrastructure ops plans without execution

Options for `ask`:
  --provider {ollama,ollama-cloud,...}   default: resolved by --profile
  --model <name>                 default: provider's resolved model
  --root <dir>                   filesystem scope (default: current directory)
  --max-iterations N             default: 20 (HYDRA_ASK_MAX_ITERATIONS to raise)
  --approval-policy allow|ask|deny
                                  default: ask

The CLI binds the default tool set (fs_read/fs_write/fs_edit, bash,
glob, grep, http_fetch, todo, memory, skills, system_stats, browser)
with `--root` pre-bound via closure — the LLM only sees args it should
care about, never the filesystem scope.

Maturity: SCAFFOLDED. Promoted by §10.29.
"""
from __future__ import annotations

import argparse
import codecs
from contextlib import ExitStack, contextmanager
from io import TextIOWrapper
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
sys.path.insert(0, str(REPO_ROOT))

from hydra.policy import POLICY_CHOICES  # noqa: E402
from hydra.providers import default_env_dir as provider_env_dir  # noqa: E402
from hydra.cli.cmd_ask import cmd_ask, register_ask_command  # noqa: E402
from hydra.cli.cmd_watch import cmd_watch, register_watch_command  # noqa: E402
from hydra.cli.cmd_doctor import cmd_doctor, register_doctor_command  # noqa: E402
from hydra.cli.cmd_update import cmd_update, register_update_command  # noqa: E402
from hydra.cli.cmd_code import cmd_code, register_code_command  # noqa: E402
# Optional loop and swarm subcommands were removed in the public build.
from hydra.cli.cmd_chat import (  # noqa: E402
    DEFAULT_MEMORY_ROOT,
    LOCAL_MEMORY_MAX_CHARS,
    cmd_chat,
    register_chat_commands,
)
from hydra.cli.cmd_chat_support import (  # noqa: E402
    cmd_skills,
    cmd_tools,
    register_chat_support_commands,
)
# SLICE 2 CUT: cmd_input removed — it was purely a loop_runtime wrapper (loop_runtime stripped).
from hydra.cli.cmd_execution import (  # noqa: E402
    cmd_execute,
    cmd_surgery,
    cmd_surgery_loop,
    register_execution_commands,
)
from hydra.cli.cmd_memory import (  # noqa: E402
    cmd_capabilities,
    cmd_local_memory,
    cmd_remember,
    cmd_source,
    cmd_wiki,
    register_memory_commands,
)
from hydra.cli.cmd_mission import cmd_continuation, cmd_mission, register_mission_commands  # noqa: E402
from hydra.cli.cmd_ops import (  # noqa: E402
    cmd_aci,
    cmd_audit,
    cmd_autonomy,
    cmd_competitive_score,
    cmd_domain_pack,
    cmd_locate,
    cmd_ops,
    cmd_status,
    cmd_task_eval,
    cmd_trace_bundle,
    cmd_capability_score,
    register_ops_commands,
    register_ops_surface_commands,
)
from hydra.cli.cmd_runtime import cmd_declarative, cmd_models, cmd_providers, cmd_roles, register_runtime_commands  # noqa: E402
from hydra.cli.cmd_setup import cmd_setup, register_setup_commands  # noqa: E402
from hydra.cli.cmd_workbench import (  # noqa: E402
    cmd_api,
    cmd_ledger,
    cmd_telegram,
    cmd_workbench,
    register_workbench_commands,
)
from hydra.cli.cmd_undo import cmd_undo, register_undo_command  # noqa: E402
from hydra.cli.cmd_personal import register_personal_commands, cmd_personal  # noqa: E402
from hydra.cli.cmd_reflex import cmd_reflex_bench, register_reflex_commands  # noqa: E402
from hydra.cli.cmd_live import cmd_live, register_live_command  # noqa: E402


# ── self-audit command ────────────────────────────────────────────────────────
def _cmd_self_audit(_args) -> int:
    """Run HYDRA's self-audit: classify->route->execute invariant checks.

    Returns exit code 0 on pass, 1 on any invariant violation.
    """
    import json as _json
    from hydra.self_audit import run_self_audit
    report = run_self_audit()
    d = report.as_dict()
    print(_json.dumps(d, indent=2))
    if report.passed:
        print("\nself-audit: PASSED — all invariants green")
        return 0
    else:
        print(f"\nself-audit: FAILED — {len(report.violations)} violation(s):")
        for v in report.violations:
            print(f"  FAIL [{v.check_id}] {v.description}")
            if v.detail:
                print(f"       {v.detail}")
        return 1

def _hydra_version() -> str:
    try:
        from importlib.metadata import version

        return version("hydraagent")
    except Exception:
        return "1.0.0"


def resolve_default_action(*, has_subcommand: bool, is_tty: bool) -> str:
    """What bare `hydra` (no subcommand) should do.

    A subcommand always passes through. With no subcommand, open the chat surface
    on an interactive terminal; otherwise (piped / no TTY) fall back to the help /
    command list, since a TUI can't be drawn without a terminal.
    """
    if has_subcommand:
        return "subcommand"
    return "chat" if is_tty else "help"


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="hydra",
        description="Hydra operator CLI — run the agent loop with default tools.",
    )
    p.add_argument("--version", action="version", version=f"hydra {_hydra_version()}")
    sub = p.add_subparsers(dest="cmd", required=False)

    register_ask_command(
        sub,
        default_env_dir=provider_env_dir(),
        policy_choices=POLICY_CHOICES,
    )

    register_watch_command(sub)
    register_doctor_command(sub)
    register_update_command(sub)

    register_chat_commands(
        sub,
        default_env_dir=provider_env_dir(),
        default_memory_root=DEFAULT_MEMORY_ROOT,
        local_memory_max_chars=LOCAL_MEMORY_MAX_CHARS,
        policy_choices=POLICY_CHOICES,
    )

    register_chat_support_commands(sub)
    # SLICE 2 CUT: register_input_command removed (loop_runtime stripped).

    register_runtime_commands(sub)

    register_mission_commands(sub)
    register_memory_commands(sub)
    register_ops_commands(sub)

    register_ops_surface_commands(sub)

    register_setup_commands(sub, default_env_dir=provider_env_dir())

    register_execution_commands(sub, policy_choices=POLICY_CHOICES)

    register_workbench_commands(sub)
    register_code_command(sub)
    # (loop + swarm command registration removed)
    # SLICE 2 CUT: register_lol_run_command and register_worker_commands removed (lol/worker sauce stripped).
    register_undo_command(sub)
    register_personal_commands(sub)
    register_reflex_commands(sub)
    register_live_command(sub)

    # self-audit: hydra self-audit
    _sa = sub.add_parser("self-audit", help="Run HYDRA's self-audit (classify->route->execute invariants)")
    _sa.set_defaults(cmd="self-audit")

    return p


@contextmanager
def _provider_directory_scope(env_dir):
    """Own the provider directory for one CLI command, including its threads/children.

    CLI dispatch owns the process environment; concurrent embedded main() calls
    are unsupported. Library callers retain explicit provider-directory arguments.
    Always restore the caller's environment, including when dispatch raises.
    """
    if env_dir is None:
        yield
        return
    previous = os.environ.get("HYDRA_ENV_DIR")
    os.environ["HYDRA_ENV_DIR"] = str(Path(env_dir).expanduser().resolve())
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop("HYDRA_ENV_DIR", None)
        else:
            os.environ["HYDRA_ENV_DIR"] = previous


_SURROGATEESCAPE_HANDLER = codecs.lookup_error("surrogateescape")
_CLI_OUTPUT_POLICIES = {
    "strict": "backslashreplace",
    "surrogateescape": "_hydra_cli_surrogateescape",
}


def _surrogateescape_output_error(error: UnicodeError) -> tuple[str | bytes, int]:
    """Preserve surrogateescaped bytes and escape other unencodable characters.

    A codec error can span raw-byte surrogates and ordinary Unicode together.
    Handle one code point at a time so a rejected Unicode character cannot turn
    adjacent preserved bytes into escape text. The codec resumes at the returned
    original-input position; it owns encoding and any incremental state.
    """
    if not isinstance(error, UnicodeEncodeError):
        raise error
    character = UnicodeEncodeError(
        error.encoding, error.object, error.start, error.start + 1, error.reason
    )
    try:
        return _SURROGATEESCAPE_HANDLER(character)
    except UnicodeEncodeError:
        return codecs.backslashreplace_errors(character)


# One private registry entry, never a replacement for a standard error handler.
codecs.register_error("_hydra_cli_surrogateescape", _surrogateescape_output_error)


@contextmanager
def _cli_output_scope():
    """Keep the caller's output encoding and escape unrepresentable characters.

    Redirected Windows streams may use a legacy code page. Both Rich output and
    ordinary model responses must remain writable there without changing the
    pipe's encoding. Supply an escape fallback for strict and surrogateescape
    output, retaining the latter's byte round trips; preserve other policies.
    The CLI owns these process streams for one invocation, as it owns the
    provider environment; restore error policies even when parsing or dispatch
    raises. In-memory captures accept Unicode and need no reconfiguration.
    """
    with ExitStack() as restore:
        for stream in (sys.stdout, sys.stderr):
            if isinstance(stream, TextIOWrapper) and stream.errors in _CLI_OUTPUT_POLICIES:
                previous_errors = stream.errors
                stream.reconfigure(errors=_CLI_OUTPUT_POLICIES[previous_errors])
                restore.callback(stream.reconfigure, errors=previous_errors)
        yield


@_cli_output_scope()
def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if getattr(args, "cmd", None) is None:
        # Bare `hydra`: open the chat surface on a terminal, else show the commands.
        if resolve_default_action(has_subcommand=False, is_tty=sys.stdin.isatty()) == "help":
            parser.print_help()
            return 0
        args = parser.parse_args(["chat"])
        args.setup_if_needed = True
    command = {
        "ask": cmd_ask,
        "watch": cmd_watch,
        "doctor": cmd_doctor,
        "update": cmd_update,
        "chat": cmd_chat,
        "tools": cmd_tools,
        # SLICE 2 CUT: "input" command removed (loop_runtime stripped).
        "skills": cmd_skills,
        "providers": cmd_providers,
        "status": cmd_status,
        "source": cmd_source,
        "mission": cmd_mission,
        "continuation": cmd_continuation,
        "wiki": cmd_wiki,
        "capabilities": cmd_capabilities,
        "aci": cmd_aci,
        "audit": cmd_audit,
        "locate": cmd_locate,
        "local-memory": cmd_local_memory,
        "remember": cmd_remember,
        "capability-score": cmd_capability_score,
        "competitive-score": cmd_competitive_score,
        "domain-pack": cmd_domain_pack,
        "ledger": cmd_ledger,
        "api": cmd_api,
        "workbench": cmd_workbench,
        "autonomy": cmd_autonomy,
        "telegram": cmd_telegram,
        "ops": cmd_ops,
        "task-eval": cmd_task_eval,
        "trace-bundle": cmd_trace_bundle,
        "models": cmd_models,
        "setup": cmd_setup,
        "roles": cmd_roles,
        "declarative": cmd_declarative,
        "execute": cmd_execute,
        "surgery": cmd_surgery,
        "surgery-loop": cmd_surgery_loop,
        "code": cmd_code,
        # (loop + swarm commands removed)
        # SLICE 2 CUT: worker + lol-run removed (worker_orchestrator/lol_runner sauce stripped).
        "undo": cmd_undo,
        "reflex-bench": cmd_reflex_bench,
        "live": cmd_live,
        "self-audit": _cmd_self_audit,
        "team": cmd_personal,
        "mcp": cmd_personal,
        "public-profiles": cmd_personal,
        "zapier": cmd_personal,
        "index": cmd_personal,
        "model-health": cmd_personal,
        "model-residency": cmd_personal,
        "memory-audit": cmd_personal,
        "maintenance": cmd_personal,
        "connections": cmd_personal,
        "tribunal": cmd_personal,
    }[args.cmd]
    with _provider_directory_scope(getattr(args, "env_dir", None)):
        return command(args)


if __name__ == "__main__":
    sys.exit(main())
