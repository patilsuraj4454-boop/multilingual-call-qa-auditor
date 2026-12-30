"""Command-line entry point for the call QA auditor.

Examples:
    python3 main.py samples/call.txt
    python3 main.py samples/bad_call.txt --format text
    python3 main.py samples/ --format text
"""

from __future__ import annotations

from call_qa.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
