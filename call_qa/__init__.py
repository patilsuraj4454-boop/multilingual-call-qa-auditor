"""Post-call multilingual QA and compliance auditor.

The public entry points are :func:`audit`, which audits one
transcript, and :func:`parse`, which turns transcript text into
speaker turns.  Everything else in the package supports those two:

- :mod:`call_qa.lexicon` - disclosure definitions and word lists
- :mod:`call_qa.parser` - transcript parsing and timestamps
- :mod:`call_qa.checks` - disclosure, language and timing checks
- :mod:`call_qa.scoring` - severity-weighted score and coaching
- :mod:`call_qa.report` - text scorecards and batch summaries
- :mod:`call_qa.cli` - command-line interface and batch mode
"""

from __future__ import annotations

from typing import Any

from .checks import run_checks
from .ml import analyse as ml_analyse, classify_text
from .parser import parse
from .scoring import build_scorecard

__all__ = ["audit", "classify_text", "ml_analyse", "parse"]


def audit(text: str) -> dict[str, Any]:
    """Audit one call transcript and return the full result.

    The result dict contains:

    - ``turns``: parsed turns, each with ``time``, ``speaker`` and
      ``text``.
    - ``flags``: every quality/compliance flag raised, each with a
      ``type`` and ``severity``.
    - ``scorecard``: ``score``, ``grade``, turn counts, coaching
      tips and the scoring breakdown.
    - ``disclosures``: per-disclosure evidence, including the
      timestamp of the first mention.
    - ``metrics``: talk ratio, duration, silence gaps and possible
      interruptions.
    - ``sentiment``: per-turn sentiment score and label.
    - ``languages``: per-turn language guess plus a call summary.
    """
    turns = parse(text)
    checked = run_checks(turns)
    scorecard = build_scorecard(turns, checked["flags"])
    result = {
        "turns": turns,
        "flags": checked["flags"],
        "scorecard": scorecard,
        "disclosures": checked["disclosures"],
        "metrics": checked["metrics"],
        "sentiment": checked["sentiment"],
        "languages": checked["languages"],
    }
    result["ml"] = ml_analyse(result, text)
    return result
