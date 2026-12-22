"""hydra.exec_backend — OS-sandboxed execution backend (Slice 8: mashup build).

Public API
----------
run_sandboxed(cmd, *, workspace, network=False, timeout, env=None) -> ExecResult

  Runs ``cmd`` (a list of strings) inside a bwrap(1) sandbox when bwrap is
  available and unprivileged user namespaces are enabled. If confinement is
  unavailable, returns a nonzero result without executing the command. Ordinary
  explicitly authorized host commands use the existing local execution tools.

Sandbox guarantees (Linux + bwrap path)
----------------------------------------
- Writes are confined to ``workspace``  (bind-mounted rw; the rest is ro or absent).
- Network is OFF by default (``--unshare-net``).  Pass ``network=True`` for the
  rare cases that need it (e.g. pip install in an isolated build).
- ``--die-with-parent`` ensures the child is reaped if the Python process exits.
- Capability probe is done once at import time and cached.

Wiring
------
worker_aci._test and worker_jobs._run_verify_commands both call run_sandboxed so
agent-issued test/verify commands run confined BY DEFAULT.
"""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from hydra.proc import _popen_args, _shell_argv

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Result type
# ---------------------------------------------------------------------------

@dataclass
class ExecResult:
    returncode: int
    stdout: str
    sandboxed: bool = False


# Exit code returned when a sandboxed command exceeds its wall-clock timeout.
# Matches coreutils `timeout` (124) so callers (worker_aci._test,
# worker_jobs._run_verify_commands) see a structured timeout as a normal
# ExecResult row in commands.tsv rather than a propagated traceback.
EXEC_TIMEOUT_EXIT_CODE = 124


# ---------------------------------------------------------------------------
# Capability probe — done once, cached in module globals
# ---------------------------------------------------------------------------

_PROBE_DONE: bool = False
_BWRAP_CAPABLE: bool = False
_BWRAP_NETWORK_CAPABLE: bool | None = None


def _user_namespaces_enabled() -> bool:
    setting = Path("/proc/sys/kernel/unprivileged_userns_clone")
    if not setting.exists():
        return True
    try:
        return setting.read_text().strip() == "1"
    except OSError:
        return False


def _probe_bwrap(*, network: bool = True) -> bool:
    """Check the requested namespace mode with a harmless sandbox command."""
    if shutil.which("bwrap") is None:
        return False
    if not _user_namespaces_enabled():
        return False
    # Quick functional test — a no-op sandbox invocation
    # Use absolute /bin/true so the path is unambiguous inside the sandbox.
    true_cmd = "/bin/true" if Path("/bin/true").exists() else "/usr/bin/true"
    try:
        r = subprocess.run(
            ["bwrap", *([] if network else ["--unshare-net"]),
             "--ro-bind", "/usr", "/usr",
             "--ro-bind", "/bin", "/bin",
             "--ro-bind-try", "/lib", "/lib",
             "--ro-bind-try", "/lib64", "/lib64",
             "--proc", "/proc", "--dev", "/dev",
             "--die-with-parent", "--new-session",
             true_cmd],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
        )
        return r.returncode == 0
    except Exception:
        return False


def _bwrap_available() -> bool:
    """Return cached capability result (probed lazily on first call)."""
    global _PROBE_DONE, _BWRAP_CAPABLE
    if not _PROBE_DONE:
        _BWRAP_CAPABLE = _probe_bwrap()
        _PROBE_DONE = True
    return _BWRAP_CAPABLE


def _bwrap_network_available() -> bool:
    """Cache network isolation separately from filesystem confinement."""
    global _BWRAP_NETWORK_CAPABLE
    if _BWRAP_NETWORK_CAPABLE is None:
        _BWRAP_NETWORK_CAPABLE = _probe_bwrap(network=False)
    return _BWRAP_NETWORK_CAPABLE


#: Kill switch for the interactive ``bash`` tool's default sandbox.  Default ON;
#: any of these values turns it off (loudly, on every call).  Never a prompt.
SHELL_SANDBOX_ENV = "HYDRA_SHELL_SANDBOX"
_SHELL_SANDBOX_OFF = frozenset({"0", "off", "false", "no", "disabled"})


def shell_sandbox_state() -> str:
    """``"on"`` | ``"off(kill switch)"`` | ``"unavailable"`` for the interactive bash tool.

    ``on``: Linux with a working bwrap -- the tool runs in the kernel sandbox.
    ``unavailable``: no bwrap here (or not Linux) -- host execution plus the static scan.
    """
    if os.environ.get(SHELL_SANDBOX_ENV, "").strip().lower() in _SHELL_SANDBOX_OFF:
        return "off(kill switch)"
    if sys.platform.startswith("linux") and _bwrap_available():
        return "on"
    return "unavailable"


def confine_shell_argv(argv: Sequence[str], workspace: Path) -> list[str]:
    """Prefix ``argv`` with bwrap: ``workspace`` read-write, everything else read-only.

    The whole filesystem stays readable (reads outside the root are not refused);
    a write anywhere but ``workspace`` fails at the kernel with EROFS, whatever the
    command text looks like.  Network is shared, like the host path.  Shared git
    state (a linked worktree's gitdir, the common objects/refs) stays read-only on
    purpose: git writes there by renaming, so any writable bind is an escape.
    """
    root = str(workspace)
    return [
        "bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc",
        "--bind", root, root, "--die-with-parent", "--new-session",
        "--chdir", root, *argv,
    ]


def _reset_capability_cache() -> None:
    """Reset the cached probe result (used in tests only)."""
    global _PROBE_DONE, _BWRAP_CAPABLE, _BWRAP_NETWORK_CAPABLE
    _PROBE_DONE = False
    _BWRAP_CAPABLE = False
    _BWRAP_NETWORK_CAPABLE = None


def _sandbox_unavailable_reason(network: bool) -> str | None:
    if not _bwrap_available():
        return (
            "bwrap sandbox unavailable; command not executed. "
            "Install bubblewrap and enable unprivileged user namespaces for sandboxed execution."
        )
    if not network and not _bwrap_network_available():
        return (
            "bwrap network isolation unavailable; command not executed. "
            "This host must permit network namespaces for offline verification."
        )
    return None


# ---------------------------------------------------------------------------
# Core sandboxed runner
# ---------------------------------------------------------------------------

def run_sandboxed(
    cmd: Sequence[str],
    *,
    workspace: Path,
    network: bool = False,
    timeout: float = 120,
    env: dict[str, str] | None = None,
) -> ExecResult:
    """Run *cmd* in an OS sandbox confined to *workspace*.

    Parameters
    ----------
    cmd:
        Command as a list of strings (not a shell string — use ``["sh", "-c", ...]``
        if you need shell expansion).
    workspace:
        Directory that the sandboxed process may READ AND WRITE.  Everything
        else is read-only (system dirs) or absent.
    network:
        ``False`` (default): ``--unshare-net`` — no outbound network.
        ``True``: host network namespace is shared (use only for pip-style installs).
    timeout:
        Wall-clock seconds before the child is killed.
    env:
        Optional environment dict.  Defaults to the current process environment.

    Returns
    -------
    ExecResult
        ``.returncode`` and ``.stdout`` (combined stdout+stderr).
    """
    workspace = Path(workspace).expanduser().resolve()

    message = _sandbox_unavailable_reason(network)
    if message:
        log.warning("hydra.exec_backend: %s", message)
        return ExecResult(returncode=126, stdout=message, sandboxed=False)
    result = _run_in_bwrap(cmd, workspace=workspace, network=network, timeout=timeout, env=env)
    return ExecResult(returncode=result.returncode, stdout=result.stdout, sandboxed=True)


def _build_bwrap_cmd(
    cmd: Sequence[str],
    *,
    workspace: Path,
    network: bool,
) -> list[str]:
    """Build the full bwrap argv."""
    bwrap = ["bwrap"]

    # --- Read-only system mounts ---
    def ro(src: str, dst: str | None = None) -> None:
        if Path(src).exists():
            bwrap.extend(["--ro-bind", src, dst or src])

    ro("/usr")
    ro("/bin")
    ro("/lib")
    ro("/lib64")
    ro("/lib32")
    ro("/etc")
    ro("/sbin")
    ro("/run/openssl", "/run/openssl")  # some distros put certs here

    # Hosted Python and virtual environments may live outside /usr (for example
    # setup-python's tool cache or a symlinked virtualenv). Expose both the
    # resolved target and the logical prefix read-only so sys.executable and
    # its installed dependencies resolve cleanly inside the sandbox.
    mounted: set[str] = set()
    for raw_prefix in sorted({sys.prefix, sys.base_prefix}):
        logical = Path(raw_prefix)
        resolved = logical.resolve()
        if not resolved.is_dir() or resolved == Path(resolved.anchor):
            continue
        if not resolved.is_relative_to('/usr') and str(resolved) not in mounted:
            ro(str(resolved))
            mounted.add(str(resolved))
        if (
            logical != resolved
            and logical != Path(logical.anchor)
            and not logical.is_relative_to('/usr')
            and str(logical) not in mounted
        ):
            ro(str(resolved), str(logical))
            mounted.add(str(logical))

    # Special filesystems
    bwrap.extend(["--proc", "/proc"])
    bwrap.extend(["--dev", "/dev"])

    # Workspace: bind rw so the command can read/write its own tree
    bwrap.extend(["--bind", str(workspace), str(workspace)])

    # Safety flags
    bwrap.append("--die-with-parent")
    bwrap.append("--new-session")

    # Network
    if not network:
        bwrap.append("--unshare-net")

    # Working directory inside the sandbox
    bwrap.extend(["--chdir", str(workspace)])

    # The actual command
    bwrap.extend(list(cmd))
    return bwrap


def _run_in_bwrap(
    cmd: Sequence[str],
    *,
    workspace: Path,
    network: bool,
    timeout: float,
    env: dict[str, str] | None,
) -> ExecResult:
    bwrap_cmd = _build_bwrap_cmd(cmd, workspace=workspace, network=network)
    try:
        proc = subprocess.run(
            bwrap_cmd,
            cwd=str(workspace),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=timeout,
            env=env,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        # check=False suppresses non-zero exit, NOT timeouts. The caller
        # (worker_aci._test / worker_jobs._run_verify_commands) expects an
        # ExecResult so the row lands in commands.tsv; return a structured
        # timeout with the partial combined output captured before the kill.
        # Note: even with text=True, TimeoutExpired.stdout is bytes when
        # stderr=STDOUT, so decode defensively.
        partial = exc.stdout
        if isinstance(partial, bytes):
            partial = partial.decode("utf-8", errors="replace")
        elif partial is None:
            partial = ""
        return ExecResult(
            returncode=EXEC_TIMEOUT_EXIT_CODE,
            stdout=partial or f"[bwrap timeout after {timeout}s]\n",
        )
    return ExecResult(returncode=proc.returncode, stdout=proc.stdout or "")


def _run_on_host(
    cmd: Sequence[str],
    *,
    workspace: Path,
    timeout: float,
    env: dict[str, str] | None,
) -> ExecResult:
    try:
        proc = subprocess.run(
            _popen_args(list(cmd)),
            cwd=str(workspace),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=timeout,
            env=env,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        # Same contract as _run_in_bwrap: surface a structured timeout rather
        # than a raw TimeoutExpired traceback to the worker.
        partial = exc.stdout
        if isinstance(partial, bytes):
            partial = partial.decode("utf-8", errors="replace")
        elif partial is None:
            partial = ""
        return ExecResult(
            returncode=EXEC_TIMEOUT_EXIT_CODE,
            stdout=partial or f"[host timeout after {timeout}s]\n",
        )
    return ExecResult(returncode=proc.returncode, stdout=proc.stdout or "")


# ---------------------------------------------------------------------------
# Shell-string variant used by the worker wiring below
# ---------------------------------------------------------------------------

def run_sandboxed_shell(
    shell_cmd: str,
    *,
    workspace: Path,
    network: bool = False,
    timeout: float = 120,
    env: dict[str, str] | None = None,
) -> ExecResult:
    """Run a shell string through the same platform shell as Hydra's tools."""
    return run_sandboxed(
        _shell_argv(shell_cmd),
        workspace=workspace,
        network=network,
        timeout=timeout,
        env=env,
    )
