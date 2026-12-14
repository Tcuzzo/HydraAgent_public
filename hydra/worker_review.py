"""Machine review gate for Hydra worker job evidence."""
from __future__ import annotations

from collections import Counter
import csv
import json
from pathlib import Path
from typing import Any

from hydra.worker_jobs import WORKER_BATCH_RESULT_SCHEMA, WORKER_JOB_RESULT_SCHEMA


WORKER_REVIEW_SCHEMA = "hydra.worker_review.v1"
_OPTIONAL_MODES = frozenset({"optional", "no_checks", "no-checks"})


class WorkerReviewError(Exception):
    """Worker evidence review failure."""


def review_worker_run(run_dir: Path) -> dict[str, Any]:
    root = run_dir.expanduser().resolve()
    if not root.is_dir():
        raise WorkerReviewError(f"run_dir is not a directory: {root}")
    result_path = root / "result.json"
    if not result_path.is_file():
        raise WorkerReviewError(f"missing worker result: {result_path}")
    result = json.loads(result_path.read_text(encoding="utf-8"))
    schema = result.get("schema")
    if schema == WORKER_BATCH_RESULT_SCHEMA:
        review = _review_batch(root, result)
    elif schema == WORKER_JOB_RESULT_SCHEMA:
        review = _review_job(root, result)
    else:
        raise WorkerReviewError(f"unsupported worker result schema: {schema!r}")
    (root / "review.json").write_text(json.dumps(review, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return review


def render_worker_review_text(review: dict[str, Any]) -> str:
    lines = [
        f"Hydra worker review: {review['verdict']}",
        f"subject: {review['subject']}",
        f"run_dir: {review['run_dir']}",
    ]
    if "verification_mode" in review and "verification_status" in review:
        lines.append(
            f"verification: {review['verification_mode']}/{review['verification_status']}"
        )
    failed = [check for check in review["checks"] if not check["passed"]]
    if failed:
        lines.append("failed_checks: " + ", ".join(check["name"] for check in failed))
    return "\n".join(lines) + "\n"


def _normalize_command(command: Any) -> str:
    if not isinstance(command, str):
        return ""
    return command.replace("\t", "    ").replace("\n", "\\n").strip()


def _load_optional_json_object(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise WorkerReviewError(f"invalid json artifact: {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise WorkerReviewError(f"expected JSON object in {path}")
    return data


def _extract_expected_commands(job: dict[str, Any], result: dict[str, Any]) -> list[str]:
    raw = job.get("verify_commands")
    if raw is None:
        raw = result.get("verify_commands")
    if raw is None:
        raw = result.get("expected_commands")
    if not isinstance(raw, list):
        return []
    return [cmd.strip() for cmd in raw if isinstance(cmd, str) and cmd.strip()]


def _is_explicit_optional(job: dict[str, Any], result: dict[str, Any]) -> bool:
    for container in (job, result):
        mode = container.get("verification_mode") or container.get("verification")
        if isinstance(mode, str) and mode.strip().lower() in _OPTIONAL_MODES:
            return True
        if container.get("no_checks") is True:
            return True
        if container.get("verification_required") is False:
            return True
    return False


def _missing_expected_commands(
    expected_commands: list[str],
    passed_rows: list[dict[str, Any]],
) -> list[str]:
    counts = Counter(_normalize_command(row.get("command", "")) for row in passed_rows)
    missing: list[str] = []
    for cmd in expected_commands:
        key = _normalize_command(cmd)
        if counts[key] > 0:
            counts[key] -= 1
        else:
            missing.append(cmd)
    return missing


def _evaluate_verification(
    *,
    commands_path: Path,
    commands: list[dict[str, Any]],
    has_valid_header: bool,
    expected_commands: list[str],
    explicit_optional: bool,
) -> dict[str, Any]:
    mode = "optional" if (explicit_optional and not expected_commands) else "required"
    failed_commands = [row for row in commands if row["exit_code"] != 0]
    passed_rows = [
        row
        for row in commands
        if row["exit_code"] == 0 and _normalize_command(row.get("command", ""))
    ]

    if failed_commands:
        missing = _missing_expected_commands(expected_commands, passed_rows)
        return {
            "mode": mode,
            "status": "failed",
            "passed": False,
            "expected_commands": expected_commands,
            "recorded_commands": len(commands),
            "failed_commands": len(failed_commands),
            "missing_commands": missing,
            "reason": f"{len(failed_commands)} failed of {len(commands)}",
        }

    if mode == "optional":
        if not commands_path.is_file() or not passed_rows:
            return {
                "mode": "optional",
                "status": "not_run",
                "passed": True,
                "expected_commands": [],
                "recorded_commands": len(commands),
                "failed_commands": 0,
                "missing_commands": [],
                "reason": "verification optional (no_checks): not_run",
            }
        return {
            "mode": "optional",
            "status": "passed",
            "passed": True,
            "expected_commands": [],
            "recorded_commands": len(passed_rows),
            "failed_commands": 0,
            "missing_commands": [],
            "reason": f"0 failed of {len(passed_rows)} (optional)",
        }

    if not commands_path.is_file():
        return {
            "mode": "required",
            "status": "missing",
            "passed": False,
            "expected_commands": expected_commands,
            "recorded_commands": 0,
            "failed_commands": 0,
            "missing_commands": list(expected_commands),
            "reason": "missing commands.tsv (verification required)",
        }

    if not has_valid_header or not passed_rows:
        return {
            "mode": "required",
            "status": "not_run",
            "passed": False,
            "expected_commands": expected_commands,
            "recorded_commands": len(commands),
            "failed_commands": 0,
            "missing_commands": list(expected_commands),
            "reason": "commands.tsv has no verification command receipts (verification required)",
        }

    if expected_commands:
        missing = _missing_expected_commands(expected_commands, passed_rows)
        if missing:
            return {
                "mode": "required",
                "status": "incomplete",
                "passed": False,
                "expected_commands": expected_commands,
                "recorded_commands": len(passed_rows),
                "failed_commands": 0,
                "missing_commands": missing,
                "reason": f"incomplete verification: missing passing receipt for {', '.join(missing)}",
            }
        return {
            "mode": "required",
            "status": "passed",
            "passed": True,
            "expected_commands": expected_commands,
            "recorded_commands": len(passed_rows),
            "failed_commands": 0,
            "missing_commands": [],
            "reason": f"0 failed of {len(passed_rows)} ({len(expected_commands)} expected verified)",
        }

    return {
        "mode": "required",
        "status": "passed",
        "passed": True,
        "expected_commands": [],
        "recorded_commands": len(passed_rows),
        "failed_commands": 0,
        "missing_commands": [],
        "reason": f"0 failed of {len(passed_rows)}",
    }


def _review_job(root: Path, result: dict[str, Any]) -> dict[str, Any]:
    diff_path = root / "diff.patch"
    commands_path = root / "commands.tsv"
    job = _load_optional_json_object(root / "job.json")
    diff_text = diff_path.read_text(encoding="utf-8") if diff_path.is_file() else ""
    commands, has_valid_header = _read_commands_with_header(commands_path)
    expected_commands = _extract_expected_commands(job, result)
    explicit_optional = _is_explicit_optional(job, result)
    verification = _evaluate_verification(
        commands_path=commands_path,
        commands=commands,
        has_valid_header=has_valid_header,
        expected_commands=expected_commands,
        explicit_optional=explicit_optional,
    )
    checks = [
        {
            "name": "result_status_passed",
            "passed": result.get("status") == "passed",
            "detail": str(result.get("status")),
        },
        {
            "name": "commands_green",
            "passed": verification["passed"],
            "status": verification["status"],
            "detail": verification["reason"],
        },
        {
            "name": "diff_nonempty",
            "passed": bool(diff_text.strip()),
            "detail": str(diff_path),
        },
    ]
    if result.get("status") != "passed" or not verification["passed"]:
        verdict = "rejected"
    elif not diff_text.strip():
        verdict = "needs-human"
    else:
        verdict = "accepted"
    return {
        "schema": WORKER_REVIEW_SCHEMA,
        "subject": "job",
        "run_dir": str(root),
        "verdict": verdict,
        "accepted": verdict == "accepted",
        "verification_mode": verification["mode"],
        "verification_status": verification["status"],
        "verification": verification,
        "result_path": str(root / "result.json"),
        "diff_path": str(diff_path),
        "commands_path": str(commands_path),
        "checks": checks,
    }


def _review_batch(root: Path, result: dict[str, Any]) -> dict[str, Any]:
    child_reviews = []
    for job in result.get("jobs", []):
        run_dir = job.get("run_dir")
        if not isinstance(run_dir, str) or not run_dir:
            raise WorkerReviewError("batch job missing run_dir")
        child_reviews.append(review_worker_run(Path(run_dir)))
    rejected = [review for review in child_reviews if review["verdict"] == "rejected"]
    needs_human = [review for review in child_reviews if review["verdict"] == "needs-human"]
    checks = [
        {
            "name": "result_status_passed",
            "passed": result.get("status") == "passed",
            "detail": str(result.get("status")),
        },
        {
            "name": "child_reviews_accepted",
            "passed": not rejected and not needs_human,
            "detail": f"{len(rejected)} rejected, {len(needs_human)} needs-human of {len(child_reviews)}",
        },
    ]
    if result.get("status") != "passed" or rejected:
        verdict = "rejected"
    elif needs_human:
        verdict = "needs-human"
    else:
        verdict = "accepted"
    return {
        "schema": WORKER_REVIEW_SCHEMA,
        "subject": "batch",
        "run_dir": str(root),
        "verdict": verdict,
        "accepted": verdict == "accepted",
        "result_path": str(root / "result.json"),
        "checks": checks,
        "child_reviews": child_reviews,
    }


def _read_commands_with_header(path: Path) -> tuple[list[dict[str, Any]], bool]:
    if not path.is_file():
        return [], False
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f, delimiter="\t")
        fieldnames = {name.strip() for name in (reader.fieldnames or []) if isinstance(name, str)}
        if not {"command", "exit_code"}.issubset(fieldnames):
            return [], False
        for row in reader:
            raw_command = row.get("command")
            raw_exit = row.get("exit_code")
            if not (raw_command or "").strip() and (raw_exit is None or not str(raw_exit).strip()):
                continue
            try:
                exit_code = int(str(raw_exit).strip()) if raw_exit is not None else 1
            except ValueError:
                exit_code = 1
            rows.append(
                {
                    "command": raw_command or "",
                    "exit_code": exit_code,
                    "duration_ms": row.get("duration_ms", ""),
                    "output": row.get("output", ""),
                }
            )
    return rows, True


def _read_commands(path: Path) -> list[dict[str, Any]]:
    rows, _ = _read_commands_with_header(path)
    return rows
