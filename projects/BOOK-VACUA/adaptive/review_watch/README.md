# Review Watch

Status: OPEN automation inside `projects/BOOK-VACUA/adaptive/`. It prepares review
material; it does not review, approve, promote or edit a source document.

## What it does
- `registry_refresh.py` reads the in-scope BOOK-VACUA documents and writes a
  fingerprint registry (`registry.json`). It never changes a source file.
- `run_watch.py` checks the registry against the working tree and writes
  `review/REVIEW.md` plus `reports/latest.md` when the sources changed.
- `restore.py` lists each guard file as intact, missing or modified, and puts
  a missing file back from the recorded Git blob.

## Guard files
These files must stay as recorded. A change to a source document changes its
fingerprint and starts a review. A change to this tooling changes the review.

| file | role |
|---|---|
| `adaptive/review_watch/registry_refresh.py` | reads sources, writes registry |
| `adaptive/review_watch/registry.json` | fingerprints of the in-scope documents |
| `adaptive/review_watch/run_watch.py` | compares registry with working tree |
| `adaptive/review_watch/README.md` | this file |

`restore-manifest.json` records the blob of each guard file. `restore.py --check`
compares the working tree with those blobs. It exits 0 only when every file is
intact.

## Commands
From the repository root:
```
python projects/BOOK-VACUA/adaptive/review_watch/restore.py --check
python projects/BOOK-VACUA/adaptive/review_watch/restore.py --restore
```

## Scope rules
- In scope: the BOOK-VACUA documents named in `registry_refresh.py`.
- Never touched: any source document, `review/REVIEW.md`, `reports/latest.md`,
  canon files, or history. `restore.py` writes a guard file only when that file
  is missing. A modified file is reported, never overwritten.

## Limits
- `restore.py` reads the local Git object store. It needs a checkout with the
  recorded blobs; it fails with a clear code when it has none.
- It restores bytes; it cannot decide why a file went missing.
- A person must resolve a modified guard file. Run the review, then record the
  new blob in a reviewed commit.
