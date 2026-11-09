"""Storyflow integrator.

The single writer of the ledger. It communicates with the sessions silently:

  * Sessions append atomically to unique inbox paths (write temp + rename),
    so the integrator never sees a torn or half-written file.
  * The integrator only reads inbox files whose quiet period has elapsed
    (mtime older than `quiet_seconds`). A file still being groomed by a
    session is simply left for the next run - no locks, no refusals.
  * SAR ids are idempotent: re-reading a file can never double-apply it.
  * The ledger is saved once, atomically, only after a fully successful pass.
    A failure leaves the ledger untouched, so the revision never advances
    on top of a failure, and failed SARs are retried next run.

The integrator never edits the Brain, Bible, bridge, or Actions files, and it
never commits; committing the integrated ledger remains an explicit step.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .drivers import LocalFS
from .ledger import Ledger
from .resolve import apply, classify
from .sar import SALError, SAR, load_sar


@dataclass
class IntegrateReport:
    considered: int = 0
    applied: int = 0
    deduped: int = 0
    skipped: int = 0
    deferred: int = 0
    failed: List[Dict[str, str]] = field(default_factory=list)
    actions: List[str] = field(default_factory=list)
    ledger_rev_before: int = 0
    ledger_rev_after: int = 0
    notices: List[str] = field(default_factory=list)

    def ok(self) -> bool:
        return not self.failed


class Integrator:
    def __init__(self, driver: LocalFS, quiet_seconds: float = 2.0,
                 clock=None):
        self.driver = driver
        self.quiet_seconds = quiet_seconds
        self.clock = clock

    # -- inbox ----------------------------------------------------------------
    def _now(self) -> float:
        return self.clock() if self.clock is not None else None

    def ripe_inbox(self) -> List[str]:
        """Inbox files whose quiet period has elapsed. Sorted by SAR id, so
        concurrent pushes are applied in a deterministic order."""
        import os
        inbox = os.path.join("storyflow", "inbox")
        files: List[str] = []
        now = self._now()
        if not self.driver.exists(inbox):
            return files
        for session in self.driver.list_dir(inbox):
            session_dir = os.path.join(inbox, session)
            for name in self.driver.list_dir(session_dir):
                path = os.path.join(session_dir, name)
                if not name.endswith(".json"):
                    continue
                if now is None:
                    files.append(path)  # test mode without clock
                    continue
                if self.driver.mtime(path) <= now - self.quiet_seconds:
                    files.append(path)
        return sorted(files)

    # -- the run ---------------------------------------------------------------
    def run(self) -> IntegrateReport:
        report = IntegrateReport()
        ledger = Ledger.load(self.driver)
        report.ledger_rev_before = ledger.rev
        paths = self.ripe_inbox()

        for path in paths:
            report.considered += 1
            try:
                sar = load_sar(path, self.driver)
            except (SALError, ValueError, KeyError) as exc:
                # Invalid record: reported, never deleted. Nothing is discarded.
                report.failed.append({"path": path, "error": str(exc)})
                continue

            if ledger.sar_processed(sar.sar_id):
                report.skipped += 1
                continue

            try:
                decision = classify(sar, ledger)
                record = apply(sar, ledger, decision)
                target = ""
                if isinstance(record, dict):
                    target = record.get("entry_id") or record.get("variant_id") or ""
                report.actions.append(f"{decision.action}:{sar.sar_id}->{target}")
                report.applied += 1
            except Exception as exc:  # noqa: BLE001 - ledger must stay clean
                report.failed.append({"path": path, "error": str(exc)})
                continue

        if report.failed:
            # Partial success is preserved for next run; ledger stays as-is.
            report.ledger_rev_after = ledger.rev
            report.notices = list(ledger.data["notices"])
            return report

        # Only genuine new work advances the ledger revision. A run that
        # merely re-saw already-processed SARs (or an empty inbox) is a no-op.
        if report.applied:
            ledger.advance_rev()
            ledger.save()
        report.ledger_rev_after = ledger.rev
        report.notices = list(ledger.data["notices"])
        return report
