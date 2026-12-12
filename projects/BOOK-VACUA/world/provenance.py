"""Record how one run produced its output.

A record states the inputs, the seed, the kernel file revision and the output
hashes. It does not prove a run is correct and it approves nothing. It lets a
person re-run the same inputs and compare results.
"""
from __future__ import annotations
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

SCHEMA = "BOOK-VACUA-RUN-RECORD/1"
KERNEL = Path(__file__).with_name("kernel.py")


class ProvenanceError(ValueError):
    pass


def digest(value: Any) -> str:
    """Stable SHA-256 of any JSON-shaped value."""
    text = json.dumps(value, sort_keys=True, ensure_ascii=False, default=str,
                      separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()


def block_revision(path: Optional[Path] = None) -> str:
    """SHA-256 of the kernel file: the model revision used by a run."""
    try:
        return hashlib.sha256(Path(path or KERNEL).read_bytes()).hexdigest()
    except OSError:
        return "unknown"


def run_record(*, inputs: Dict[str, Any], outputs: Any, seed: Any,
               notes: Optional[List[str]] = None, kind: str = "holistic_run",
               kernel_path: Optional[Path] = None) -> Dict[str, Any]:
    """Build one run record. A missing seed or empty input blocks the record."""
    if seed is None:
        raise ProvenanceError("seed required; an unknown seed cannot be re-run")
    if type(inputs) is not dict or not inputs:
        raise ProvenanceError("inputs required")
    return {
        "schema": SCHEMA,
        "kind": kind,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "seed": seed,
        "kernel_sha256": block_revision(kernel_path),
        "inputs_sha256": digest(inputs),
        "outputs_sha256": digest(outputs),
        "assumptions": list(notes or []),
        "status": "RECORDED_NOT_APPROVED",
    }


def record_name(record: Dict[str, Any]) -> str:
    stamp = record["created_at"].replace(":", "").replace("-", "")[:15]
    return f"{stamp}-{record['outputs_sha256'][:12]}.json"


def write_record(record: Dict[str, Any], directory: Any) -> Path:
    """Write one record into a directory. An existing name is never replaced."""
    if type(record) is not dict or record.get("schema") != SCHEMA:
        raise ProvenanceError("not a run record")
    p = Path(os.path.abspath(directory))
    p.mkdir(parents=True, exist_ok=True)
    path = p / record_name(record)
    if path.exists():
        raise ProvenanceError("record already exists")
    path.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path
