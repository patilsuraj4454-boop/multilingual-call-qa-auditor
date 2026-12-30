"""Backwards-compatible entry point for the call QA auditor.

The implementation lives in the :mod:`call_qa` package; this module
re-exports the original public names so existing code such as
``from qa import audit, parse`` keeps working unchanged.
"""

from __future__ import annotations

from call_qa import audit, parse
from call_qa.cli import audit_directory, audit_file
from call_qa.lexicon import DISCLOSURES, NEGATIVE, POSITIVE
from call_qa.report import format_batch_text, format_text_report

__all__ = [
    "DISCLOSURES",
    "NEGATIVE",
    "POSITIVE",
    "audit",
    "audit_directory",
    "audit_file",
    "format_batch_text",
    "format_text_report",
    "parse",
]
