"""Build a bounded BOOK-VACUA source snapshot. Never modify source or canon."""
import argparse
import hashlib
import json
from pathlib import Path

def blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()

def read_safe(root, relative):
    root = Path(root).resolve()
    relative = Path(relative)
    if relative.is_absolute() or not relative.parts:
        raise ValueError("Expected a nonempty relative source path")
    if any(part in ("..", ".") for part in relative.parts):
        raise ValueError("Unsafe source path")
    target = root / relative
    current = root
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            raise ValueError("Symlink source denied")
    try:
        resolved = target.resolve(strict=True)
        resolved.relative_to(root)
    except (ValueError, OSError, RuntimeError) as exc:
        raise ValueError("Source missing or outside permitted root") from exc
    if not resolved.is_file():
        raise ValueError("Required source is not a regular file: " + str(relative))
    with resolved.open("rb") as f:
        data = f.read(524289)
    if len(data) > 524288:
        raise ValueError("Source exceeds 512 KiB")
    return data

def brain_projection(data):
    lines = data.decode("utf-8").splitlines()
    parts = []
    for heading in ("## Law", "## Index", "## BOOK-VACUA"):
        if lines.count(heading) != 1:
            raise ValueError("Missing or ambiguous Brain section")
        start = lines.index(heading)
        end = start + 1
        while end < len(lines) and not lines[end].startswith("## "):
            end += 1
        parts.append("\n".join(lines[start:end]).strip())
    return ("\n\n".join(parts) + "\n").encode("utf-8")

def snapshot(main_root, work_root):
    sources = {}
    manifest = []
    def include(root, ref, path, category, project_brain=False):
        original = read_safe(root, path)
        selected = brain_projection(original) if project_brain else original
        sid = ref + ":" + path
        sources[sid] = {"content": selected.decode("utf-8"), "blob_sha": blob(selected),
            "repository_blob_sha": blob(original), "source_class": category,
            "content_kind": "PROJECTED" if project_brain else "ORIGINAL"}
        manifest.append({"source_id": sid, "repository_blob_sha": blob(original),
            "selected_content_blob_sha": blob(selected), "source_class": category})
    include(main_root, "main", "canon/BRAIN.md", "BRAIN_WITH_PATCH_STATUSES", True)
    include(main_root, "main", "canon/BOOK-VACUA-TRUSTED-INJECTIONS.md", "OPERATIONAL_SPECIFICATION")
    include(main_root, "main", "projects/BOOK-VACUA/WORKING-BIBLE.md", "OPEN_WORKING_NOTES")
    for path in ("BOOK_VACUA_SESSION_ANCHOR.md", "Book_of_Vacua_Perplexity_Session_Instructions.md"):
        include(work_root, "book-vacua/memory-bank", path, "OPERATIONAL_SPECIFICATION")
    for directory in ("handoffs/BOOK-VACUA", "projects/BOOK-VACUA/records"):
        base = Path(work_root) / directory
        if base.is_symlink():
            raise ValueError("Symlink directory denied")
        if base.exists():
            for path in sorted(base.rglob("*")):
                if path.is_symlink():
                    raise ValueError("Symlink entry denied")
                if path.is_file() and path.suffix.lower() in (".md", ".json"):
                    include(work_root, "book-vacua/memory-bank", path.relative_to(work_root).as_posix(), "HANDOFF_OR_WORKING_RECORD")
                    if len(sources) > 500:
                        raise ValueError("Snapshot source count exceeds limit")
    result = {"project_id": "BOOK-VACUA", "sources": sources, "manifest": manifest,
        "policy": "Preserve source statuses; no canon promotion. Refresh assessments when referenced content changes.",
        "handoff_status": "AVAILABLE" if any(x["source_id"].startswith("book-vacua/memory-bank:handoffs/") for x in manifest) else "NO_SAVED_HANDOFF"}
    if len(json.dumps(result).encode()) > 1048576:
        raise ValueError("Snapshot exceeds 1 MiB; use a narrower approved selection")
    return result

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("main_root")
    parser.add_argument("work_root")
    parser.add_argument("output")
    args = parser.parse_args()
    main_root, work_root, out = [Path(v).resolve() for v in (args.main_root, args.work_root, args.output)]
    if main_root == work_root:
        raise SystemExit("Separate source checkouts required")
    for source_root in (main_root, work_root):
        if out == source_root or out.is_relative_to(source_root):
            raise SystemExit("Output must be outside both source checkouts")
    result = snapshot(main_root, work_root)
    out.mkdir(parents=True, exist_ok=False)
    (out / "source_snapshot.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    (out / "manifest.json").write_text(json.dumps(result["manifest"], indent=2), encoding="utf-8")
    print(json.dumps({"status": "SNAPSHOT_BUILT", "source_count": len(result["sources"]), "handoff_status": result["handoff_status"]}))

if __name__ == "__main__":
    main()
