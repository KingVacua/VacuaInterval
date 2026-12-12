# Self-restoration

The review-watch guard files are `README.md`, `refresh_registry.py`,
`registry.json` and `review_watch.py` in this folder. `restore-manifest.json`
records the Git blob of each one. `restore.py` compares the working tree with
those blobs.

```
python projects/BOOK-VACUA/adaptive/review_watch/restore.py --check
python projects/BOOK-VACUA/adaptive/review_watch/restore.py --restore
```

`--check` prints one line per file: `intact`, `missing`, `modified` or
`unsafe`. It exits 0 only when every file is intact. `--restore` writes back a
missing file from the recorded blob in the local Git object store. It never
overwrites a modified file and never commits. A person must resolve a modified
file. Narrative sources, `review/REVIEW.md` and `reports/latest.md` are never
written.

A changed guard file changes the review, so the manifest is evidence, not an
approval. To accept a new guard file, run the review, then record the new blob
in a reviewed commit that says why.
