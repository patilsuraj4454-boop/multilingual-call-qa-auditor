"""Severity-weighted scoring, grades and coaching tips.

Every call starts at 100 points.  Each flag deducts points according
to its severity, and polite agent turns earn a small bonus back.
The full breakdown is returned with the scorecard so a reviewer can
see exactly where points were lost instead of trusting a bare
number.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from .lexicon import COACHING_TIPS, DISCLOSURE_BY_NAME, POSITIVE
from .parser import Turn

STARTING_SCORE = 100

# Points deducted per flag, by severity.  A single critical failure
# (for example no recording notice, or abusive language) costs more
# than several minor ones, which matches how call QA scorecards are
# usually weighted.
SEVERITY_DEDUCTIONS: dict[str, int] = {
    "critical": 15,
    "major": 8,
    "minor": 3,
}

# Polite language earns one point per agent turn that uses it, up to
# this cap, so courtesy can soften a score but never mask failures.
MAX_POSITIVE_BONUS = 5

GRADE_THRESHOLDS: tuple[tuple[int, str], ...] = (
    (85, "A"),
    (70, "B"),
    (50, "C"),
    (0, "D"),
)


def grade_for_score(score: int) -> str:
    """Return the letter grade for a 0-100 score."""
    for threshold, grade in GRADE_THRESHOLDS:
        if score >= threshold:
            return grade
    return "D"


def positive_bonus(turns: list[Turn]) -> int:
    """Count the courtesy bonus earned by polite agent turns."""
    polite_turns = 0
    for turn in turns:
        if turn["speaker"] != "Agent":
            continue
        if any(
            re.search(pattern, turn["text"], re.IGNORECASE)
            for pattern in POSITIVE
        ):
            polite_turns += 1
    return min(MAX_POSITIVE_BONUS, polite_turns)


def coaching_for_flags(flags: list[dict[str, Any]]) -> list[str]:
    """Map flags to deduplicated coaching tips, in flag order.

    Skipped disclosures get their disclosure-specific tip prefixed
    with the disclosure name; every other flag type uses the shared
    tip table from the lexicon.
    """
    tips: list[str] = []
    seen: set[str] = set()
    for flag in flags:
        if flag["type"] == "skipped_disclosure":
            definition = DISCLOSURE_BY_NAME.get(flag.get("disclosure", ""))
            if definition is not None:
                tip = (
                    f"Add missing disclosure: {definition.name} - "
                    f"{definition.coaching_tip}"
                )
            else:
                tip = f"Add missing disclosure: {flag.get('disclosure')}"
        else:
            tip = COACHING_TIPS.get(flag["type"], "")
        if tip and tip not in seen:
            seen.add(tip)
            tips.append(tip)
    return tips


def build_scorecard(
    turns: list[Turn],
    flags: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build the scorecard dict for one audited call.

    The returned dict keeps the original keys (``score``, ``grade``,
    ``agent_turns``, ``customer_turns``, ``coaching``) and adds
    ``severity_counts`` plus a ``breakdown`` showing the starting
    score, deductions by severity and by flag type, the courtesy
    bonus, and the final clamped score.
    """
    deductions_by_severity: Counter[str] = Counter()
    deductions_by_type: Counter[str] = Counter()
    severity_counts: Counter[str] = Counter()
    for flag in flags:
        severity = flag.get("severity", "minor")
        deduction = SEVERITY_DEDUCTIONS.get(severity, SEVERITY_DEDUCTIONS["minor"])
        deductions_by_severity[severity] += deduction
        deductions_by_type[flag["type"]] += deduction
        severity_counts[severity] += 1

    bonus = positive_bonus(turns)
    raw_score = STARTING_SCORE - sum(deductions_by_severity.values()) + bonus
    score = max(0, min(100, raw_score))

    return {
        "score": score,
        "grade": grade_for_score(score),
        "agent_turns": sum(1 for turn in turns if turn["speaker"] == "Agent"),
        "customer_turns": sum(
            1 for turn in turns if turn["speaker"] == "Customer"
        ),
        "coaching": coaching_for_flags(flags),
        "severity_counts": {
            severity: severity_counts.get(severity, 0)
            for severity in SEVERITY_DEDUCTIONS
        },
        "breakdown": {
            "starting_score": STARTING_SCORE,
            "deductions_by_severity": dict(deductions_by_severity),
            "deductions_by_type": dict(deductions_by_type),
            "total_deductions": sum(deductions_by_severity.values()),
            "positive_bonus": bonus,
            "final_score": score,
        },
    }
