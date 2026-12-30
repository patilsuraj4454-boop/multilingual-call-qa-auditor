"""Command-line interface, including batch mode.

Usage::

    python3 main.py samples/call.txt              # JSON (default)
    python3 main.py samples/call.txt --format text
    python3 main.py samples/                      # batch: a directory
    python3 main.py --batch samples/ --format text

A single transcript file prints that call's audit.  A directory
audits every ``.txt`` transcript inside it and prints per-file
results plus an aggregate summary.  ``--batch`` forces directory
treatment and is accepted for clarity in scripts.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from . import audit
from .report import format_batch_text, format_text_report, summarise_batch

TRANSCRIPT_SUFFIXES = (".txt",)


def audit_file(path: Path) -> dict[str, Any]:
    """Audit one transcript file, reading it as UTF-8 text."""
    return audit(path.read_text(encoding="utf-8"))


def audit_directory(directory: Path) -> dict[str, Any]:
    """Audit every transcript in a directory and summarise the batch.

    Files are processed in name order so output is deterministic.
    Each per-file entry carries the score, grade, flags and
    disclosure evidence; the summary aggregates scores, grades, flag
    counts and the most-missed disclosures across the batch.
    """
    entries: list[dict[str, Any]] = []
    for path in sorted(directory.iterdir()):
        if not path.is_file() or path.suffix.lower() not in TRANSCRIPT_SUFFIXES:
            continue
        result = audit_file(path)
        entries.append(
            {
                "file": path.name,
                "score": result["scorecard"]["score"],
                "grade": result["scorecard"]["grade"],
                "flags": result["flags"],
                "disclosures": result["disclosures"],
                "dominant_language": result["languages"]["dominant_language"],
                "agent_talk_ratio": result["metrics"]["agent_talk_ratio"],
            }
        )
    return {
        "directory": str(directory),
        "files": entries,
        "summary": summarise_batch(entries),
    }


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser for the command-line interface."""
    parser = argparse.ArgumentParser(
        description=(
            "Multilingual call QA auditor: audit one transcript "
            "file, or a whole directory of transcripts in batch mode."
        )
    )
    parser.add_argument(
        "transcript",
        help="Transcript file to audit, or a directory for batch mode.",
    )
    parser.add_argument(
        "--format",
        choices=("json", "text"),
        default="json",
        help="Output format (default: json).",
    )
    parser.add_argument(
        "--batch",
        action="store_true",
        help="Treat the path as a directory of transcripts.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the CLI and return a process exit code."""
    args = build_parser().parse_args(argv)
    path = Path(args.transcript)
    if not path.exists():
        print(f"error: no such file or directory: {path}", file=sys.stderr)
        return 2

    if args.batch or path.is_dir():
        if not path.is_dir():
            print(f"error: batch path is not a directory: {path}", file=sys.stderr)
            return 2
        batch = audit_directory(path)
        if args.format == "text":
            print(format_batch_text(batch))
        else:
            print(json.dumps(batch, indent=2, ensure_ascii=False))
        return 0

    result = audit_file(path)
    if args.format == "text":
        print(format_text_report(result, title=f"Call QA Scorecard: {path.name}"))
    else:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
