"""Compare ops/SYSTEM-STATE.md with its Notion mirror and fail on drift.

The file wins when the two sides disagree, so this check lists what the file
says that the page does not, and what the page says that the file does not.

The mirror line itself is skipped: each side names the other one, so the two
lines can never hold the same words. A line wrap is not a difference, and code
formatting is not a difference, so both sides are joined and stripped first.

Usage:
    NOTION_TOKEN=<token> python3 bridge/tools/state_drift.py
    python3 bridge/tools/state_drift.py --file ops/SYSTEM-STATE.md --page-id <id>

Exit codes: 0 match, 1 drift, 2 cannot run (no token, file missing, API error).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

PAGE_ID = "43679322-5307-8184-97de-cce966656913"
NOTION_VERSION = "2022-06-28"
MIRROR_PREFIX = "mirror in "


def normalize(text: str) -> str:
    """Collapse whitespace and drop code marks, which only one side shows."""
    return " ".join(text.replace("`", "").split())


def file_blocks(text: str) -> list[str]:
    """Split the Markdown into sentences. A wrapped line continues a block."""
    blocks: list[str] = []
    cur: str | None = None
    for raw in text.splitlines():
        s = raw.strip()
        if not s:
            if cur is not None:
                blocks.append(cur)
            cur = None
            continue
        if s.startswith("# "):
            continue
        if s.startswith("- "):
            if cur is not None:
                blocks.append(cur)
            cur = s[2:]
            continue
        cur = s if cur is None else cur + " " + s
    if cur is not None:
        blocks.append(cur)
    out = []
    for b in blocks:
        b = normalize(b)
        if b and not b.lower().startswith(MIRROR_PREFIX):
            out.append(b)
    return out


def notion_text(results: list[dict]) -> list[str]:
    """Keep the paragraphs and bullets of one Notion API page of blocks."""
    out = []
    for b in results:
        kind = b.get("type")
        if kind not in ("paragraph", "bulleted_list_item"):
            continue
        rich = (b.get(kind) or {}).get("rich_text") or []
        text = normalize("".join(t.get("plain_text", "") for t in rich))
        if text and not text.lower().startswith(MIRROR_PREFIX):
            out.append(text)
    return out


def notion_blocks(page_id: str, token: str) -> list[str]:
    blocks: list[str] = []
    cursor = None
    while True:
        url = "https://api.notion.com/v1/blocks/%s/children?page_size=100" % page_id
        if cursor:
            url += "&start_cursor=" + cursor
        req = urllib.request.Request(
            url,
            headers={
                "Authorization": "Bearer " + token,
                "Notion-Version": NOTION_VERSION,
            },
        )
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.load(r)
        blocks.extend(notion_text(data.get("results", [])))
        if not data.get("has_more"):
            return blocks
        cursor = data.get("next_cursor")


def drift(file_lines: list[str], notion_lines: list[str]) -> tuple[list[str], list[str]]:
    missing = [l for l in file_lines if l not in notion_lines]
    extra = [l for l in notion_lines if l not in file_lines]
    return missing, extra


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Compare the state file with its Notion page.")
    ap.add_argument("--file", default="ops/SYSTEM-STATE.md")
    ap.add_argument("--page-id", default=PAGE_ID)
    a = ap.parse_args(argv)

    token = os.environ.get("NOTION_TOKEN", "").strip()
    if not token:
        print("NOTION_TOKEN is not set. This check reads the Notion page, so it cannot run.")
        return 2
    path = Path(a.file)
    if not path.is_file():
        print("File not found: " + str(path))
        return 2

    file_lines = file_blocks(path.read_text(encoding="utf-8"))
    try:
        notion_lines = notion_blocks(a.page_id, token)
    except urllib.error.HTTPError as e:
        print("Notion answered HTTP %s. Check that the token can read the page." % e.code)
        return 2
    except urllib.error.URLError as e:
        print("Cannot reach Notion: %s" % e.reason)
        return 2

    missing, extra = drift(file_lines, notion_lines)
    if not missing and not extra:
        print("State matches: %d sentences on both sides." % len(file_lines))
        return 0

    print("State drift: %d missing in Notion, %d extra in Notion." % (len(missing), len(extra)))
    for l in missing:
        print("  In file, not in Notion: " + l[:160])
    for l in extra:
        print("  In Notion, not in file: " + l[:160])
    print("Change the page and the file until they agree, then run again.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
