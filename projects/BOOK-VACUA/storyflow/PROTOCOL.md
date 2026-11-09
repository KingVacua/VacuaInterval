# Storyflow Sync — Implementation Map (v0.1)

Status: implemented on branch `book-vacua/storyflow-sync`. Not merged, not deployed.

The hardware metaphor maps to real modules:

| Metaphor | Module | Role |
|---|---|---|
| Bootloader | `boot.py` | Startup: verify install, pull packet, create tray, load contract |
| Drivers | `drivers.py` | Atomic storage adapters (`LocalFS`, `GitFS`) |
| Kernel | `sar.py`, `ledger.py` | SAR records; the single-writer shared story ledger |
| Circuits | `resolve.py` | Nine deterministic conflict rules, fixed order |
| Mesh | `storyflow/inbox/*`, `storyflow/ledger/` | Append-only per-session inboxes feeding one ledger |
| Power source | `bus.py` | Budgeted, prioritized task traffic with exponential backoff |

## Silent coordination contract

Sessions and the integrator never interrupt each other:

1. **Append-only, unique paths.** Each session writes only
   `storyflow/inbox/<session>/<sar-id>.json`. No session can overwrite another.
2. **Atomic writes.** Temp file + rename means a reader never sees a torn file.
3. **Quiet period.** The integrator only reads inbox files older than
   `quiet_seconds` (default 2s). A file still being groomed is simply left for
   the next run — no locks, no refusals, no interruptions.
4. **Idempotent SAR ids.** Re-reading a file can never double-apply it.
5. **Clean-hands ledger.** The ledger is saved once, atomically, only after a
   fully successful pass. A failed run leaves it untouched, so the ledger
   revision never advances on top of a failure.

## Scope boundary

The integrator touches only `projects/BOOK-VACUA/storyflow/`. It never edits
Brain, Bible, bridge, monitor, or Actions files, and it never commits; the
commit after integration remains an explicit step.

## Canon authority (per Vacua's standing approval, 2026-10-31)

- User-approved SARs become CANON automatically through rules 1–7.
- Assistant-proposed SARs land as OPEN until approved at a checkpoint.
- Contradictions become variants; canon is never overwritten.
- LOCKED / RETIRED status requires Vacua's explicit decision.
