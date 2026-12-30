"""Parsing of timestamped call transcripts into speaker turns.

The expected transcript format is one turn per line::

    [00:01] Agent: Namaskar, mi Rahul boltoy.
    [00:08] Customer: Ho, sanga.

Timestamps may be ``mm:ss`` or ``hh:mm:ss`` and the square brackets
are optional.  ``Graahak`` / ``Grahak`` (Marathi for "customer") and
a few other speaker aliases are accepted and normalised to
``"Agent"`` or ``"Customer"``.  A line that does not start a new
turn is treated as a continuation of the previous turn, which copes
with wrapped lines from manual transcription.  Lines before the
first recognised turn are ignored.
"""

from __future__ import annotations

import re
from typing import Any

Turn = dict[str, Any]

AGENT_ALIASES = {"agent", "representative", "executive", "caller"}
CUSTOMER_ALIASES = {"customer", "graahak", "grahak", "client"}

_SPEAKER_PATTERN = "|".join(
    sorted(AGENT_ALIASES | CUSTOMER_ALIASES, key=len, reverse=True)
)

_TURN_RE = re.compile(
    r"^\[?(?P<time>\d{1,2}:\d{2}(?::\d{2})?)\]?\s*"
    r"(?P<speaker>" + _SPEAKER_PATTERN + r")\s*:\s*(?P<text>.*)$",
    re.IGNORECASE,
)

# A turn line without a timestamp is still a turn; it is stamped
# 00:00 and the timing heuristics simply see a zero gap for it.
_UNTIMED_TURN_RE = re.compile(
    r"^(?P<speaker>" + _SPEAKER_PATTERN + r")\s*:\s*(?P<text>.*)$",
    re.IGNORECASE,
)


def normalise_speaker(raw_speaker: str) -> str:
    """Return ``"Agent"`` or ``"Customer"`` for a raw speaker label."""
    if raw_speaker.strip().lower() in AGENT_ALIASES:
        return "Agent"
    return "Customer"


def timestamp_to_seconds(timestamp: str) -> int:
    """Convert an ``mm:ss`` or ``hh:mm:ss`` timestamp to seconds.

    Unparseable values return 0 rather than raising, so one bad
    timestamp cannot sink an otherwise usable transcript.
    """
    parts = timestamp.strip().split(":")
    try:
        numbers = [int(part) for part in parts]
    except ValueError:
        return 0
    if len(numbers) == 2:
        minutes, seconds = numbers
        return minutes * 60 + seconds
    if len(numbers) == 3:
        hours, minutes, seconds = numbers
        return hours * 3600 + minutes * 60 + seconds
    return 0


def seconds_to_timestamp(total_seconds: int) -> str:
    """Format a number of seconds back as ``mm:ss`` (or ``hh:mm:ss``)."""
    total_seconds = max(0, int(total_seconds))
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    if hours:
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    return f"{minutes:02d}:{seconds:02d}"


def parse(text: str) -> list[Turn]:
    """Parse transcript text into a list of turns.

    Each turn is a dict with ``time`` (the timestamp as written, or
    ``"00:00"`` when the line had none), ``speaker`` (``"Agent"`` or
    ``"Customer"``) and ``text`` (what was said, stripped).
    """
    turns: list[Turn] = []
    for raw_line in text.strip().splitlines():
        line = raw_line.strip()
        if not line:
            continue
        match = _TURN_RE.match(line)
        if match:
            turns.append(
                {
                    "time": match.group("time"),
                    "speaker": normalise_speaker(match.group("speaker")),
                    "text": match.group("text").strip(),
                }
            )
            continue
        untimed = _UNTIMED_TURN_RE.match(line)
        if untimed:
            turns.append(
                {
                    "time": "00:00",
                    "speaker": normalise_speaker(untimed.group("speaker")),
                    "text": untimed.group("text").strip(),
                }
            )
            continue
        if turns:
            # Wrapped continuation of the previous speaker's turn.
            previous = turns[-1]
            previous["text"] = (previous["text"] + " " + line).strip()
    return turns


def word_count(text: str) -> int:
    """Count whitespace-separated words in a piece of text."""
    return len(text.split())
