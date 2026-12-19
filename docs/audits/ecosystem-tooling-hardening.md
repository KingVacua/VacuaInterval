# Ecosystem tooling hardening audit

Date: 2026-12-19
Scope: `ecosystem/lint_workflows.py`, `renewal_checks.py`, `renewal_cli.py`,
`renewal_core.py`, `renewal_limits.py`, `renewal_qubo.py`, and the
`ecosystem/registry.json` and `ecosystem/renewal_items.json` inputs.

This was an adversarial, read-only-input audit. The tools remain stdlib-only and
make no network calls. Tests were written first in `ecosystem/test_hardening.py`
and failed against the old code before the fixes were applied.

## Findings fixed

### EH-01 Input faults caused tracebacks or silent passes

Location: both CLIs, workflow/registry reads, renewal item/state/ledger reads.

- Missing, empty, corrupt, wrong-type, non-UTF-8, duplicate-key, `NaN`, and
  over-1-MiB JSON inputs now fail with one `Error:` line and a nonzero exit.
- Missing root or workflow directory, empty workflow directory, empty/comment-only
  workflow files, non-mapping YAML roots, NUL/control bytes, invalid UTF-8, and
  over-1-MiB workflow files now fail the same way.
- The old `renewal_cli` path returned status 0 for unreadable items unless
  `--strict`; that silent pass is removed. A missing items file is now always a
  fault.
- Optional `--ledger` and `--state` paths now fail plainly when named but
  missing, corrupt, oversized, or wrongly shaped.

### EH-02 CLI arguments and limits were not validated

Location: `argparse` setup in both CLIs, `renewal_core.validate`,
`renewal_limits.merged_policy`, `renewal_qubo.solve`, `renewal_cli.run`.

- Unknown flags, missing values, extra positional arguments, bad integers, bad
  dates, and invalid run limits print one `Error: invalid ...` line, return
  nonzero, and emit no usage dump or traceback.
- Run limits are bounded: `--capacity` 1-1000, `--seed` 0-2^32-1,
  `--max-seconds` finite and greater than 0 up to 60.
- Item policy limits are checked for type, range, unknown keys, and valid retry
  backoff lists. Bool values are not accepted as integers.
- `run`, policy merging, and the QUBO solver also reject bad limits when called
  directly from Python.

### EH-03 Item schema accepted bad ids, duplicates, unknown fields, and wrong types

Location: `renewal_core.validate`, `renewal_checks.run_check/run_all`.

- IDs must be safe non-empty identifiers (`[A-Za-z0-9][A-Za-z0-9._-]{0,63}`).
  Invalid ids are reported as `item[n]:BAD_ID` without echoing the bad text.
- Duplicate ids, duplicate dependencies, duplicate option ids, and cycles are
  refused.
- Unknown item fields are refused with `UNKNOWN_FIELD`. Unknown fields in
  `check`, `options`, and `policy` are refused too.
- Wrong-type titles, dates, dependencies, successors, lanes, targets, options,
  checks, flags, and policies produce schema problems instead of crashes.
- Checks require a safe relative path and required text for substring checks.
  `run_check` now catches filesystem errors and returns `UNKNOWN`; `UNKNOWN` is
  reported as `CHECK_UNKNOWN` and can no longer leave an item `FRESH`.
- State validation rejects wrong-type lanes, counters, leases, attempts, and
  unknown state keys.

### EH-04 Outputs were written directly and could follow symlinks

Location: report/summary/github-output writes in both CLIs.

- All requested outputs use a temporary file in the target directory followed by
  `os.replace`; append-style outputs read the old file, append in the temporary
  file, then replace.
- Symlink outputs are refused. Output directories must already exist. Failed
  writes remove the temporary file and leave the old output untouched.
- Outputs that point at an input file (including check target files under
  `--root`) are refused so inputs stay read-only.
- Only named outputs are created or changed.

### EH-05 Error and report output was not deterministic or sorted

Location: report JSON in `lint_workflows.py` and `renewal_cli.py`.

- JSON reports are written with `sort_keys=True` and a trailing newline, so
  repeated runs over the same inputs produce identical bytes.
- Workflow files, findings, stale registry entries, units, and dependency edges
  are sorted deterministically. A repeated seed run produced identical report
  and summary bytes.

### EH-06 Plain error lines could leak filesystem paths

Location: all CLI error paths and schema labels.

- Error messages use fixed descriptions such as `items file missing`,
  `registry JSON is invalid`, and `output path is a symlink`; they do not include
  input paths, temp paths, exception reprs, or environment values.
- Invalid item ids are not echoed in validation problems.
- Tests run with a secret environment variable and temp paths and assert they do
  not appear in error output.

## Inputs reviewed

- `ecosystem/registry.json` parses as a valid object, uses `mode: enforce`, and
  passes `lint_workflows.py --strict` with `OK;WORKFLOWS:37`.
- `ecosystem/renewal_items.json` passes `core.validate` with no problems. Its
  root policies are accepted by the new policy checks (including the intentional
  `max_effort_per_batch: 0` on `root-story`). No input data file was changed.

## Behaviour notes for Jermont

- Report mode still exits 0 for schema findings unless `--strict` is passed;
  `make test`, the existing report-mode tests, and the documented report-only
  contract expect that. Missing or malformed files now always fail instead.
  Jermont should decide if schema findings in report mode should also become
  nonzero.
- The policy and CLI bounds above are hardening choices; Jermont should confirm
  the ranges if a future lane needs larger limits.
- Workflow validation is a standard-library structural check (empty, mapping
  shape, encoding, size, control bytes), not a full YAML parser. A future change
  can add a pinned YAML dependency only if the project accepts one.
- Report mode's existing finding output still names workflow files and details;
  error output is what avoids filesystem paths. If workflow names themselves
  must never appear in logs, that is a separate policy decision.

## Tests and checks

- `python3 -m unittest discover -s ecosystem -p 'test_*.py'`: 68 tests passed
  (47 existing + 21 new hardening tests).
- `python3 ecosystem/lint_workflows.py --strict`: `OK;WORKFLOWS:37`.
- `make test`: passed.
- `ecosystem-lint` CI runs the unittest suite and the strict lint workflow;
  `pre-push audit` CI runs the repository audit gates. Results are on the pull
  request and newest `main` run.
