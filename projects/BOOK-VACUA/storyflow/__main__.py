"""Storyflow CLI.

Usage:
  python -m storyflow init                     # create mesh directories + ledger
  python -m storyflow pull --entities a,b      # session startup packet
  python -m storyflow push --session S --file sars.json
  python -m storyflow integrate                # single-writer integration run

Paths are always relative to the checkout root. Run from the repository root:
  python -m projects.BOOK-VACUA.storyflow ...
"""
from __future__ import annotations

import argparse
import json
import sys

from .drivers import LocalFS
from .ledger import Ledger
from .sar import SAR
from .steps import pull, push
from .integrator import Integrator


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="storyflow")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("init", help="create storyflow directories and empty ledger")

    p = sub.add_parser("pull", help="fetch the packet for given entities")
    p.add_argument("--entities", required=True, help="comma-separated entity names")

    p = sub.add_parser("push", help="append SARs to this session's inbox")
    p.add_argument("--session", required=True)
    p.add_argument("--file", required=True, help="JSON file: list of SAR objects")

    sub.add_parser("integrate", help="run the integrator once")
    sub.add_argument("--quiet-seconds", type=float, default=2.0)

    args = parser.parse_args(argv)
    driver = LocalFS(".")

    if args.cmd == "init":
        driver.write_atomic("storyflow/ledger/ledger.json", json.dumps({
            "rev": 0, "entries": {}, "variants": {}, "unplaced": [],
            "notices": [], "processed_sars": [],
        }, indent=2))
        driver.write_atomic("storyflow/inbox/.keep", "")
        print("storyflow initialized")
        return 0

    if args.cmd == "pull":
        packet = pull(driver, [e.strip() for e in args.entities.split(",") if e.strip()])
        print(json.dumps(packet, indent=2, default=str))
        return 0

    if args.cmd == "push":
        sars = [SAR.from_dict(d) for d in json.load(open(args.file))]
        result = push(driver, sars)
        print(json.dumps(result, indent=2))
        return 0

    if args.cmd == "integrate":
        report = Integrator(driver, quiet_seconds=args.quiet_seconds).run()
        print(json.dumps({
            "ok": report.ok(),
            "considered": report.considered,
            "applied": report.applied,
            "skipped": report.skipped,
            "failed": report.failed,
            "ledger_rev": report.ledger_rev_after,
            "notices": report.notices,
        }, indent=2))
        return 0 if report.ok() else 1

    return 1


if __name__ == "__main__":
    sys.exit(main())
