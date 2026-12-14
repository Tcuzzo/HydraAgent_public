"""Sealed RED contract for HydraAgent_public uplift built via BACKS CLI (`bin/backs build`):
1. `hydra status` returns a real, plain-English live status verdict (repo + self-audit + skills + providers), never the dead 'verifier package removed' stub.
2. `hydra skills doctor` has zero `missing_core_skills` (brainstorming, test-driven-development, verification-before-completion all ship as real trusted local skills).
3. `hydra roles` never prints blank `model= ` when a route model is unset; it prints `model=auto-discover` cleanly.
4. `ruff check hydra/ core/ gateways/ tools/` passes cleanly with 0 lint errors (excluding any test-only intentional fixtures if marked noqa).
"""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import sys

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]


def _run_hydra(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "hydra", *args],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


def test_hydra_status_returns_real_plain_english_verdict() -> None:
    proc = _run_hydra("status")
    assert proc.returncode == 0, proc.stderr
    out = proc.stdout.lower()
    assert "verifier package removed" not in out
    assert "self-audit" in out or "self_audit" in out
    assert "skills" in out
    assert "providers" in out or "ready" in out


def test_hydra_skills_doctor_has_no_missing_core_skills() -> None:
    from hydra.skill_spine import skill_doctor_report

    report = skill_doctor_report()
    assert report["missing_core_skills"] == [], report
    proc = _run_hydra("skills", "doctor")
    assert proc.returncode == 0, proc.stderr
    assert "missing_core_skills: none" in proc.stdout


def test_hydra_roles_never_prints_blank_model_field() -> None:
    proc = _run_hydra("roles")
    assert proc.returncode == 0, proc.stderr
    assert "model= " not in proc.stdout
    for role in ("planner:", "doer:", "auditor:"):
        assert role in proc.stdout


def test_hydra_public_codebase_has_zero_ruff_errors() -> None:
    ruff_candidate = Path(sys.executable).with_name("ruff")
    ruff_exe = str(ruff_candidate) if ruff_candidate.is_file() else shutil.which("ruff")
    if not ruff_exe:
        pytest.skip("ruff binary is not installed; install the [dev] or [test] extra to run lint checks")
    cmd = [ruff_exe, "check", "hydra/", "core/", "gateways/", "tools/"]
    proc = subprocess.run(cmd, cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=60, check=False)
    assert proc.returncode == 0, f"ruff found lint errors:\n{proc.stdout}\n{proc.stderr}"
