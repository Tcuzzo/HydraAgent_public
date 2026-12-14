"""RED-first contract tests for hydra.worker_review verification states (VER-02)."""
from __future__ import annotations

import json
from pathlib import Path

from hydra.worker_jobs import WORKER_BATCH_RESULT_SCHEMA, WORKER_JOB_RESULT_SCHEMA, WORKER_JOB_SCHEMA
from hydra.worker_review import review_worker_run


def _make_run_dir(
    root: Path,
    *,
    status: str = "passed",
    diff_text: str = "diff --git a/app.py b/app.py\n+value = 1\n",
    commands_tsv: str | None = None,
    job_payload: dict | None = None,
    result_extra: dict | None = None,
) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    result = {"schema": WORKER_JOB_RESULT_SCHEMA, "status": status}
    if result_extra:
        result.update(result_extra)
    (root / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    if diff_text is not None:
        (root / "diff.patch").write_text(diff_text, encoding="utf-8")
    if commands_tsv is not None:
        (root / "commands.tsv").write_text(commands_tsv, encoding="utf-8")
    if job_payload is not None:
        (root / "job.json").write_text(json.dumps(job_payload, indent=2), encoding="utf-8")
    return root


def test_missing_commands_tsv_is_rejected_when_verification_required(tmp_path: Path) -> None:
    run_dir = _make_run_dir(
        tmp_path / "missing_tsv",
        commands_tsv=None,
        job_payload={
            "schema": WORKER_JOB_SCHEMA,
            "job_id": "job-missing-tsv",
            "goal": "fix bug",
            "plan": "fix bug",
            "actions": [],
            "verify_commands": ["pytest -q"],
        },
    )
    review = review_worker_run(run_dir)
    assert review["verdict"] == "rejected"
    assert review["accepted"] is False
    assert review["verification_mode"] == "required"
    assert review["verification_status"] == "missing"
    cmd_check = next(c for c in review["checks"] if c["name"] == "commands_green")
    assert cmd_check["passed"] is False


def test_missing_commands_tsv_without_job_json_is_rejected_by_default(tmp_path: Path) -> None:
    run_dir = _make_run_dir(tmp_path / "missing_tsv_no_job", commands_tsv=None)
    review = review_worker_run(run_dir)
    assert review["verdict"] == "rejected"
    assert review["accepted"] is False
    assert review["verification_mode"] == "required"
    assert review["verification_status"] == "missing"


def test_empty_commands_tsv_header_only_is_rejected(tmp_path: Path) -> None:
    run_dir = _make_run_dir(
        tmp_path / "empty_tsv",
        commands_tsv="command\texit_code\tduration_ms\toutput\n",
        job_payload={
            "schema": WORKER_JOB_SCHEMA,
            "job_id": "job-empty-tsv",
            "goal": "fix bug",
            "plan": "fix bug",
            "actions": [],
            "verify_commands": ["pytest -q"],
        },
    )
    review = review_worker_run(run_dir)
    assert review["verdict"] == "rejected"
    assert review["accepted"] is False
    assert review["verification_mode"] == "required"
    assert review["verification_status"] == "not_run"
    cmd_check = next(c for c in review["checks"] if c["name"] == "commands_green")
    assert cmd_check["passed"] is False


def test_empty_commands_tsv_without_expected_list_is_rejected(tmp_path: Path) -> None:
    run_dir = _make_run_dir(
        tmp_path / "empty_tsv_no_job",
        commands_tsv="command\texit_code\n",
    )
    review = review_worker_run(run_dir)
    assert review["verdict"] == "rejected"
    assert review["accepted"] is False
    assert review["verification_mode"] == "required"
    assert review["verification_status"] == "not_run"


def test_incomplete_command_receipt_is_rejected(tmp_path: Path) -> None:
    run_dir = _make_run_dir(
        tmp_path / "incomplete_tsv",
        commands_tsv="command\texit_code\tduration_ms\toutput\npytest -q\t0\t12\tok\n",
        job_payload={
            "schema": WORKER_JOB_SCHEMA,
            "job_id": "job-incomplete",
            "goal": "fix bug",
            "plan": "fix bug",
            "actions": [],
            "verify_commands": ["pytest -q", "ruff check ."],
        },
    )
    review = review_worker_run(run_dir)
    assert review["verdict"] == "rejected"
    assert review["accepted"] is False
    assert review["verification_mode"] == "required"
    assert review["verification_status"] == "incomplete"
    assert review["verification"]["missing_commands"] == ["ruff check ."]
    cmd_check = next(c for c in review["checks"] if c["name"] == "commands_green")
    assert cmd_check["passed"] is False


def test_failed_command_receipt_is_rejected(tmp_path: Path) -> None:
    run_dir = _make_run_dir(
        tmp_path / "failed_tsv",
        commands_tsv=(
            "command\texit_code\tduration_ms\toutput\n"
            "pytest -q\t0\t12\tok\n"
            "ruff check .\t1\t8\tlint fail\n"
        ),
        job_payload={
            "schema": WORKER_JOB_SCHEMA,
            "job_id": "job-failed-cmd",
            "goal": "fix bug",
            "plan": "fix bug",
            "actions": [],
            "verify_commands": ["pytest -q", "ruff check ."],
        },
    )
    review = review_worker_run(run_dir)
    assert review["verdict"] == "rejected"
    assert review["accepted"] is False
    assert review["verification_status"] == "failed"


def test_full_matching_successful_receipt_is_accepted(tmp_path: Path) -> None:
    run_dir = _make_run_dir(
        tmp_path / "full_pass",
        commands_tsv=(
            "command\texit_code\tduration_ms\toutput\n"
            "pytest -q\t0\t12\t1 passed\n"
            "ruff check .\t0\t5\tall checks passed\n"
        ),
        job_payload={
            "schema": WORKER_JOB_SCHEMA,
            "job_id": "job-full-pass",
            "goal": "fix bug",
            "plan": "fix bug",
            "actions": [],
            "verify_commands": ["pytest -q", "ruff check ."],
        },
    )
    review = review_worker_run(run_dir)
    assert review["verdict"] == "accepted"
    assert review["accepted"] is True
    assert review["verification_mode"] == "required"
    assert review["verification_status"] == "passed"
    assert review["verification"]["missing_commands"] == []


def test_explicit_optional_no_checks_job_accepted_with_not_run_status(tmp_path: Path) -> None:
    run_dir = _make_run_dir(
        tmp_path / "optional_no_checks",
        commands_tsv=None,
        job_payload={
            "schema": WORKER_JOB_SCHEMA,
            "job_id": "job-docs-only",
            "goal": "update readme",
            "plan": "update readme",
            "actions": [],
            "verify_commands": [],
            "verification_mode": "optional",
        },
    )
    review = review_worker_run(run_dir)
    assert review["verdict"] == "accepted"
    assert review["accepted"] is True
    assert review["verification_mode"] == "optional"
    assert review["verification_status"] == "not_run"


def test_explicit_no_checks_flag_in_result_accepted_with_not_run_status(tmp_path: Path) -> None:
    run_dir = _make_run_dir(
        tmp_path / "result_no_checks",
        commands_tsv="command\texit_code\n",
        result_extra={"no_checks": True},
    )
    review = review_worker_run(run_dir)
    assert review["verdict"] == "accepted"
    assert review["accepted"] is True
    assert review["verification_mode"] == "optional"
    assert review["verification_status"] == "not_run"


def test_optional_job_with_failed_command_is_still_rejected(tmp_path: Path) -> None:
    run_dir = _make_run_dir(
        tmp_path / "optional_failed_cmd",
        commands_tsv="command\texit_code\npytest -q\t1\n",
        result_extra={"no_checks": True},
    )
    review = review_worker_run(run_dir)
    assert review["verdict"] == "rejected"
    assert review["accepted"] is False
    assert review["verification_status"] == "failed"


def test_declared_verify_commands_cannot_be_bypassed_by_optional_flag(tmp_path: Path) -> None:
    run_dir = _make_run_dir(
        tmp_path / "bypass_attempt",
        commands_tsv=None,
        job_payload={
            "schema": WORKER_JOB_SCHEMA,
            "job_id": "job-bypass",
            "goal": "edit code",
            "plan": "edit code",
            "actions": [],
            "verify_commands": ["pytest -q"],
            "no_checks": True,
        },
    )
    review = review_worker_run(run_dir)
    assert review["verdict"] == "rejected"
    assert review["accepted"] is False
    assert review["verification_mode"] == "required"
    assert review["verification_status"] == "missing"


def test_batch_rejects_child_without_verification_receipt(tmp_path: Path) -> None:
    child = _make_run_dir(tmp_path / "child", commands_tsv=None)
    batch_dir = tmp_path / "batch"
    batch_dir.mkdir()
    (batch_dir / "result.json").write_text(
        json.dumps(
            {
                "schema": WORKER_BATCH_RESULT_SCHEMA,
                "status": "passed",
                "jobs": [{"run_dir": str(child)}],
            }
        ),
        encoding="utf-8",
    )
    review = review_worker_run(batch_dir)
    assert review["verdict"] == "rejected"
    assert review["accepted"] is False
