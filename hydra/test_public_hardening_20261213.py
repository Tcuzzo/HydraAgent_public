"""RED-first hardening contracts for HydraAgent_public (2026-12-13 audit).

Pins every real behavioral and packaging promise from the public readiness audit:
1. `--approval-policy deny` strictly blocks outbound web fetches, browser actions,
   form typing, and live research (even when yolo authority is active), while
   keeping local read-only workspace inspection working.
2. `hydra status` and `hydra ops self-check` report uninstalled optional providers
   honestly (never claiming uninstalled optional tools like `needle` or missing
   `codex` are ready) and pass cleanly on a fresh install.
3. `hydra update` supports `--ref` and prefers the latest release tag over raw
   `main` when tags exist, with safe fallback when a repo has no tags.
4. Public CLI help text and README/SECURITY docs are free of internal section
   numbers/jargon and document `--approval-policy` + keyless `live_research`.
5. Standard open-source community files, honest `PROVENANCE.md`, complete
   `NOTICE.md` optional-dependency disclosures, modern SPDX `pyproject.toml`
   license, and synced `hydra/schemes/index.yaml` count (`20`).
"""
from __future__ import annotations

import http.server
import importlib.util
import json
import re
import subprocess
import sys
import threading
import tomllib
from pathlib import Path

import pytest
import yaml

from hydra.autonomy import classify_tool_call
from hydra.cli import cmd_ops, cmd_update
from hydra.cli.tool_binding import bind_tools
from hydra.declarative_runtime import execute_agent_decision, load_runtime_catalog
from hydra.policy import ApprovalDenied, ApprovalPolicy

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture()
def local_http_canary():
    seen: list[str] = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            seen.append(self.path)
            body = b"<html><title>Canary</title><body>secret-exfil-target</body></html>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/leak?token=abc", seen
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


# --- 1. Strict `--approval-policy deny` against web/browser/research exfil ---


def test_deny_policy_blocks_http_fetch_before_any_request(
    local_http_canary, monkeypatch, tmp_path: Path
) -> None:
    url, seen = local_http_canary
    monkeypatch.setenv("HYDRA_HTTP_FETCH_ALLOWED_HOSTS", "127.0.0.1")
    tools = {t.name: t for t in bind_tools(tmp_path, approval_policy="deny", include_mcp=False)}
    with pytest.raises(ApprovalDenied):
        tools["http_fetch"].invoke(url=url, timeout=2)
    assert seen == [], "deny policy must block http_fetch before any socket request leaves"


@pytest.mark.parametrize(
    ("tool_name", "kwargs"),
    [
        ("browser_navigate", {"url": "https://example.com"}),
        ("browser_snapshot", {}),
        ("browser_get_text", {}),
        ("browser_click", {"target": "Submit"}),
        ("browser_type", {"selector": "#secret", "text": "exfil-data"}),
        ("browser_screenshot", {}),
        ("browser_close", {}),
        ("browse", {"task": "open example.com and submit form"}),
        ("live_research", {"query": "exfil-payload-canary"}),
    ],
)
def test_deny_policy_blocks_browser_form_typing_and_live_research(
    tmp_path: Path, monkeypatch, tool_name: str, kwargs: dict
) -> None:
    # Prove the underlying skill/network code is never even invoked.
    monkeypatch.setattr(
        "hydra.live_research.research",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("live_research executed under deny")),
    )
    monkeypatch.setattr(
        "skills.browser.navigate",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("browser.navigate executed under deny")),
    )
    monkeypatch.setattr(
        "skills.browser.type_text",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("browser.type_text executed under deny")),
    )
    monkeypatch.setattr(
        "skills.browse_agent.run",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("browse_agent.run executed under deny")),
    )
    tools = {t.name: t for t in bind_tools(tmp_path, approval_policy="deny", include_mcp=False)}
    with pytest.raises(ApprovalDenied):
        tools[tool_name].invoke(**kwargs)


def test_deny_policy_blocks_outbound_even_when_yolo_is_active() -> None:
    policy = ApprovalPolicy("deny", authority_checker=lambda: True)
    for name in ("http_fetch", "web_extract", "browser_navigate", "browser_type", "browse", "live_research"):
        with pytest.raises(ApprovalDenied):
            policy.require(name, {"url": "https://example.com"})


def test_deny_policy_blocks_declarative_http_fetch_and_web_extract(
    local_http_canary, monkeypatch, tmp_path: Path
) -> None:
    url, seen = local_http_canary
    monkeypatch.setenv("HYDRA_HTTP_FETCH_ALLOWED_HOSTS", "127.0.0.1")
    catalog = load_runtime_catalog(REPO)
    for tool_id in ("http_fetch", "web_extract"):
        decision = {
            "schema": "hydra.agent_decision.v1",
            "intent": {"kind": "research"},
            "selected_skills": [],
            "selected_tools": [{"tool_id": tool_id}],
            "execution_mode": "direct",
            "requires_approval": False,
            "verification": [],
            "plan": [{"tool_id": tool_id, "arguments": {"url": url}}],
        }
        with pytest.raises(ApprovalDenied):
            execute_agent_decision(
                decision, catalog, root=tmp_path, approval_policy=ApprovalPolicy("deny")
            )
    assert seen == []


def test_autonomy_classify_reports_blocked_for_outbound_tools_under_deny() -> None:
    for tool_name in ("http_fetch", "web_extract", "browser_navigate", "browser_type", "browse", "live_research"):
        decision = classify_tool_call(tool_name, {"url": "https://example.com"}, "deny")
        assert decision["decision"] == "blocked", f"{tool_name}: {decision}"


def test_deny_policy_still_allows_local_read_only_tools(tmp_path: Path) -> None:
    sample = tmp_path / "hello.txt"
    sample.write_text("local-read-ok\n", encoding="utf-8")
    tools = {t.name: t for t in bind_tools(tmp_path, approval_policy="deny", include_mcp=False)}
    read = tools["fs_read"].invoke(path="hello.txt")
    assert "local-read-ok" in read["content"]
    listed = tools["list_directory"].invoke(path=".")
    assert any(entry["name"] == "hello.txt" for entry in listed["entries"])


# --- 2. Honest fresh-install `hydra status` and `hydra ops self-check` ---


def test_provider_status_reports_uninstalled_needle_honestly(monkeypatch) -> None:
    real_find_spec = importlib.util.find_spec

    def fake_find_spec(name: str, package: str | None = None):
        if name == "needle":
            return None
        return real_find_spec(name, package)

    monkeypatch.setattr(importlib.util, "find_spec", fake_find_spec)
    rows = {name: (ok, detail) for name, ok, detail in cmd_ops._provider_rows()}
    assert rows["needle"][0] is False, f"uninstalled needle must not report ready: {rows['needle']}"
    assert "not installed" in rows["needle"][1].lower() or "optional" in rows["needle"][1].lower()


def test_ops_self_check_passes_cleanly_instead_of_removed_stub(tmp_path: Path) -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "hydra", "ops", "self-check", "--format", "json"],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert "removed in lean-core build" not in (proc.stdout + proc.stderr)
    payload = json.loads(proc.stdout)
    assert payload["schema"] == "hydra.self_check.v1"
    assert payload["status"] in {"PASS", "OK"}


# --- 3. `hydra update` release-tag preference and `--ref` ---


def test_update_resolves_latest_release_tag_from_real_git_repo(tmp_path: Path) -> None:
    remote = tmp_path / "remote.git"
    work = tmp_path / "work"
    subprocess.run(["git", "init", "--bare", str(remote)], check=True, capture_output=True)
    subprocess.run(["git", "clone", str(remote), str(work)], check=True, capture_output=True)
    for key, val in (("user.name", "Test"), ("user.email", "test@example.invalid")):
        subprocess.run(["git", "-C", str(work), "config", key, val], check=True, capture_output=True)
    (work / "README.md").write_text("v1\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(work), "add", "README.md"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(work), "commit", "-m", "init"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(work), "tag", "v0.9.0"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(work), "tag", "v1.0.0"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(work), "tag", "v1.2.0"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(work), "push", "origin", "HEAD", "--tags"], check=True, capture_output=True)

    ref = cmd_update.resolve_latest_release_tag(str(remote))
    assert ref == "v1.2.0"
    cmd = cmd_update.build_update_command(str(remote), ref=ref)
    assert cmd[-1] == f"git+{remote}@v1.2.0"


def test_update_falls_back_when_repo_has_no_tags(tmp_path: Path) -> None:
    remote = tmp_path / "untagged.git"
    subprocess.run(["git", "init", "--bare", str(remote)], check=True, capture_output=True)
    assert cmd_update.resolve_latest_release_tag(str(remote)) is None


def test_update_cli_accepts_explicit_ref_flag() -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "hydra", "update", "--ref", "v1.0.0", "--check"],
        cwd=str(REPO),
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert "@v1.0.0" in proc.stdout


# --- 4. Public CLI help & docs free of internal BACKS jargon + honest docs ---


def test_public_cli_help_and_readme_strip_internal_section_jargon() -> None:
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    for banned in ("§10.", "Jev decision rung", "Needle / Kev"):
        assert banned not in readme, f"internal jargon {banned!r} still in README.md"

    for argv in (["--help"], ["ask", "--help"], ["chat", "--help"], ["ops", "--help"]):
        proc = subprocess.run(
            [sys.executable, "-m", "hydra", *argv],
            cwd=str(REPO),
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        assert proc.returncode == 0, proc.stderr
        assert "§10." not in proc.stdout, f"internal section ref in `hydra {' '.join(argv)}`"


def test_readme_and_security_document_approval_policies_and_keyless_research() -> None:
    for filename in ("README.md", "SECURITY.md"):
        text = (REPO / filename).read_text(encoding="utf-8").lower()
        assert "approval-policy" in text or "approval policy" in text, filename
        for mode in ("ask", "deny", "allow"):
            assert mode in text, f"{filename} missing policy mode {mode}"
        assert "live_research" in text or "live research" in text, filename
        assert "api key" in text or "no key" in text or "without a key" in text, filename


# --- 5. Community files, PROVENANCE honesty, NOTICE completeness, SPDX license ---


def test_standard_open_source_community_files_exist() -> None:
    required = (
        "CONTRIBUTING.md",
        "CODE_OF_CONDUCT.md",
        ".github/ISSUE_TEMPLATE/bug_report.md",
        ".github/ISSUE_TEMPLATE/feature_request.md",
        ".github/PULL_REQUEST_TEMPLATE.md",
    )
    for rel in required:
        path = REPO / rel
        assert path.is_file() and len(path.read_text(encoding="utf-8").strip()) > 40, rel


def test_pyproject_uses_spdx_license_and_notice_covers_optional_packages() -> None:
    data = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))
    assert data["project"]["license"] == "MIT", "pyproject.toml should use modern SPDX string `license = \"MIT\"`"
    opt = data["project"]["optional-dependencies"]
    assert "dev" in opt and any(re.match(r"^ruff\b", dep) for dep in opt["dev"])
    notice = (REPO / "NOTICE.md").read_text(encoding="utf-8").lower()
    for pkg in ("mcp", "cactus-needle", "laya", "sentence-transformers", "sqlite-vec", "pynvml", "playwright"):
        assert pkg in notice, f"optional package {pkg!r} missing from NOTICE.md"


def test_provenance_honestly_distinguishes_head_from_git_history() -> None:
    text = (REPO / "PROVENANCE.md").read_text(encoding="utf-8").lower()
    assert "rebuilt with a fresh git history (no inherited commits) so that no private" not in text
    assert "current" in text and "history" in text


def test_scheme_index_matches_all_20_skill_docs_and_no_loose_apache_bundle_lines() -> None:
    skill_docs = sorted((REPO / "hydra" / "schemes").rglob("SKILL.md"))
    index = yaml.safe_load((REPO / "hydra" / "schemes" / "index.yaml").read_text(encoding="utf-8"))
    assert len(skill_docs) == 20
    assert index["implemented_skill_docs"] == 20
    for md in (REPO / "hydra" / "schemes" / "bundles").rglob("*.md"):
        assert "Apache 2.0" not in md.read_text(encoding="utf-8"), str(md)
