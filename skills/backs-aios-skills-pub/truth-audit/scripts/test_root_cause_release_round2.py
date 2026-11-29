"""Focused regressions from the 0.9.10 independent source review."""
from __future__ import annotations

import contextlib
import io
import pathlib
import tempfile
import unittest

import ledger


class RootCauseReleaseRound2Test(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.log = self.root / "ledger.jsonl"

    def run_ledger(self, *args: str) -> int:
        return ledger.main(["--ledger", str(self.log), *args])

    def add(self) -> None:
        self.assertEqual(0, self.run_ledger(
            "add", "--id", "DEV-01", "--sev", "P2", "--title", "missing receipt",
            "--evidence", "receipt absent", "--root-cause", "unconfirmed",
            "--fix-seam", "parser", "--proof", "receipt observed", "--by", "owner",
        ))

    def lane(self, status: str, cause: str) -> pathlib.Path:
        path = self.root / "lane.md"
        path.write_text(
            "### DEV-01 · P2 · missing receipt\n"
            f"- status: {status}\n- surface: CLI\n- evidence: receipt absent\n"
            f"- root cause: {cause}\n- fix seam: parser\n- proof of done: receipt observed\n",
            encoding="utf-8",
        )
        return path

    def test_exact_amend_retry_is_byte_stable_but_new_note_is_history(self) -> None:
        self.add()
        command = ("amend", "DEV-01", "--by", "review", "--root-cause", "confirmed",
                   "--note", "identity checked")
        self.assertEqual(0, self.run_ledger(*command))
        before = (self.log.read_bytes(), ledger.head_path(self.log).read_bytes())
        self.assertEqual(0, self.run_ledger(*command))
        self.assertEqual(before, (self.log.read_bytes(), ledger.head_path(self.log).read_bytes()))
        self.assertEqual(0, self.run_ledger(*command[:-1], "new independent observation"))
        self.assertEqual(3, len(ledger.read_events(self.log)))
        self.assertEqual(0, self.run_ledger("check"))

    def test_blank_cause_line_is_legacy_omission_not_erase_advice(self) -> None:
        lane = self.lane("OPEN", "confirmed")
        self.assertEqual(0, self.run_ledger("import-lane", str(lane), "--by", "owner"))
        before = (self.log.read_bytes(), ledger.head_path(self.log).read_bytes())
        lane.write_text(lane.read_text(encoding="utf-8").replace(
            "- root cause: confirmed", "- root cause:"), encoding="utf-8")
        self.assertEqual(0, self.run_ledger("import-lane", str(lane), "--by", "owner"))
        self.assertEqual(before, (self.log.read_bytes(), ledger.head_path(self.log).read_bytes()))

    def test_closed_to_adjudicated_names_successor_not_impossible_status(self) -> None:
        self.add()
        self.assertEqual(0, self.run_ledger("status", "DEV-01", "PLANNED", "--by", "owner"))
        self.assertEqual(0, self.run_ledger("status", "DEV-01", "IN-BUILD", "--by", "owner", "--builder", "build"))
        self.assertEqual(0, self.run_ledger("status", "DEV-01", "PROVEN", "--by", "review", "--evidence", "proof"))
        self.assertEqual(0, self.run_ledger("status", "DEV-01", "CLOSED", "--by", "grade", "--evidence", "verdict"))
        before = (self.log.read_bytes(), ledger.head_path(self.log).read_bytes())
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(1, self.run_ledger(
                "import-lane", str(self.lane("ADJUDICATED-NOT-A-BUG", "unconfirmed")), "--by", "owner"))
        self.assertIn("linked successor", err.getvalue())
        self.assertNotIn("use `ledger.py status", err.getvalue())
        self.assertEqual(before, (self.log.read_bytes(), ledger.head_path(self.log).read_bytes()))


if __name__ == "__main__":
    unittest.main()
