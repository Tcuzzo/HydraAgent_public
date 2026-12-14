"""hydra update — pull the latest Hydra release from GitHub, in one command.

`hydra update` prefers the latest published release tag (or an explicit
`--ref <tag|branch|sha>`) and falls back safely to the repository's default
branch when no release tags exist yet. Use `--check` to inspect the resolved
install command without running it, or `--repo` to update from a fork.
"""
from __future__ import annotations

import argparse
import importlib.metadata as _md
import subprocess
import sys

from packaging.version import InvalidVersion, Version

DEFAULT_REPO_URL = "https://github.com/Tcuzzo/HydraAgent_public.git"

#: A pip install that hangs (network stall, resolver loop) must not wedge the CLI.
UPDATE_TIMEOUT_SECONDS = 600.0
#: Bounded lookup timeout for checking remote release tags.
TAG_DISCOVERY_TIMEOUT_SECONDS = 15.0
#: Conventional exit status for a command that ran out of time.
TIMEOUT_EXIT_CODE = 124


def _clean_git_url(repo_url: str) -> str:
    url = str(repo_url or "").strip()
    if url.startswith("git+"):
        url = url[4:]
    return url


def resolve_latest_release_tag(
    repo_url: str, *, timeout: float = TAG_DISCOVERY_TIMEOUT_SECONDS
) -> str | None:
    """Return the highest semantic-version release tag on `repo_url`, or None.

    Uses `git ls-remote --tags --refs` so no clone is needed. Prefers stable
    releases over pre-releases; returns None when git is unavailable, the remote
    is unreachable, or the repository has no semver tags yet.
    """
    clean_url = _clean_git_url(repo_url)
    if not clean_url:
        return None
    try:
        proc = subprocess.run(
            ["git", "ls-remote", "--tags", "--refs", clean_url],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None

    stable: list[tuple[Version, str]] = []
    prereleases: list[tuple[Version, str]] = []
    for line in proc.stdout.splitlines():
        parts = line.split("\t", 1)
        if len(parts) != 2:
            continue
        ref_name = parts[1].strip()
        if not ref_name.startswith("refs/tags/"):
            continue
        tag = ref_name.removeprefix("refs/tags/")
        raw = tag[1:] if tag.startswith(("v", "V")) else tag
        try:
            parsed = Version(raw)
        except InvalidVersion:
            continue
        (prereleases if parsed.is_prerelease else stable).append((parsed, tag))

    candidates = stable or prereleases
    if not candidates:
        return None
    return max(candidates, key=lambda item: item[0])[1]


def build_update_command(repo_url: str, *, ref: str | None = None) -> list[str]:
    """The pip command that force-reinstalls Hydra from a release tag or branch.

    `--force-reinstall` is required because the package version may match an
    already-installed build, so a plain `-U` would skip the update.
    """
    spec = repo_url if repo_url.startswith("git+") else f"git+{repo_url}"
    clean_ref = (ref or "").strip()
    if clean_ref:
        spec = f"{spec}@{clean_ref}"
    return [sys.executable, "-m", "pip", "install", "--upgrade", "--force-reinstall", spec]


def _build_cmd(repo_url: str, ref: str | None) -> list[str]:
    if not ref:
        return build_update_command(repo_url)
    try:
        return build_update_command(repo_url, ref=ref)
    except TypeError:
        return build_update_command(f"{repo_url}@{ref}")


def register_update_command(sub) -> None:
    p = sub.add_parser("update", help="update Hydra to the latest release from GitHub (one command)")
    p.add_argument("--repo", default=DEFAULT_REPO_URL, help="repo URL to update from (default: the public repo)")
    p.add_argument(
        "--ref",
        default=None,
        help="git tag, branch, or commit to install (default: latest release tag, falling back to default branch)",
    )
    p.add_argument("--check", action="store_true", help="print the current version + update command without installing")


def _installed_version() -> str:
    try:
        return _md.version("hydraagent")
    except _md.PackageNotFoundError:
        return "unknown (running from a source checkout)"


def cmd_update(args: argparse.Namespace) -> int:
    explicit_ref = getattr(args, "ref", None)
    target_ref = explicit_ref.strip() if isinstance(explicit_ref, str) and explicit_ref.strip() else None
    if target_ref is None:
        target_ref = resolve_latest_release_tag(args.repo)
    cmd = _build_cmd(args.repo, target_ref)
    current = _installed_version()
    target_label = f"ref {target_ref}" if target_ref else "default branch (no release tags found)"

    if args.check:
        print(f"Hydra {current} installed.")
        print(f"Target:       {target_label}")
        print("Update with:  " + " ".join(cmd))
        return 0

    print(f"Updating Hydra from {args.repo} ({target_label})\n(current: {current}) ...", flush=True)
    try:
        rc = subprocess.call(cmd, timeout=UPDATE_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired as exc:
        print(f"hydra update: timed out after {exc.timeout:g}s — "
              f"{' '.join(str(part) for part in (exc.cmd or cmd))}. "
              "Run the pip command manually, or check your network.",
              file=sys.stderr)
        return TIMEOUT_EXIT_CODE
    if rc != 0:
        print("hydra update: failed — run the pip command above manually, or check your network.",
              file=sys.stderr)
        return rc
    print("\nUpdated Hydra successfully. Run `hydra doctor` to check dependencies.", flush=True)
    return 0
