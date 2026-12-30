"""Human-readable scorecard reports and batch aggregation.

The JSON output is the machine-readable form of an audit; this
module renders the same result as a plain-text scorecard a team
lead can read or paste into a review note, and summarises a batch
of audited transcripts into aggregate numbers.
"""

from __future__ import annotations

from collections import Counter
from typing import Any


def _flag_line(flag: dict[str, Any]) -> str:
    """Render one flag as a single report line."""
    severity = flag.get("severity", "minor").upper()
    when = flag.get("time", "--:--")
    message = flag.get("message", flag["type"])
    return f"  [{severity}] {when} {flag['type']}: {message}"


def format_text_report(result: dict[str, Any], title: str | None = None) -> str:
    """Render one audit result as a plain-text scorecard."""
    scorecard = result["scorecard"]
    metrics = result["metrics"]
    lines: list[str] = []
    lines.append("=" * 60)
    lines.append(title or "Call QA Scorecard")
    lines.append("=" * 60)
    lines.append(
        f"Score: {scorecard['score']}/100   Grade: {scorecard['grade']}"
    )
    lines.append(
        f"Turns: {scorecard['agent_turns']} agent / "
        f"{scorecard['customer_turns']} customer   "
        f"Duration: {metrics['duration_seconds']}s"
    )
    lines.append(
        f"Talk ratio: agent {metrics['agent_talk_ratio']:.0%} / "
        f"customer {metrics['customer_talk_ratio']:.0%}   "
        f"Longest silence: {metrics['longest_silence_seconds']:.0f}s"
    )
    lines.append(
        f"Dominant language: {result['languages']['dominant_language']}"
    )
    lines.append("")

    lines.append("Disclosures:")
    for name, entry in result["disclosures"].items():
        if entry["disclosed"]:
            lines.append(
                f"  [OK]      {entry['label']} "
                f"(first at {entry['first_time']})"
            )
        else:
            lines.append(
                f"  [MISSING] {entry['label']} "
                f"({entry['severity']}) - {name}"
            )
    lines.append("")

    if result["flags"]:
        lines.append(f"Flags ({len(result['flags'])}):")
        lines.extend(_flag_line(flag) for flag in result["flags"])
    else:
        lines.append("Flags: none")
    lines.append("")

    breakdown = scorecard["breakdown"]
    lines.append("Scoring breakdown:")
    lines.append(f"  Starting score:    {breakdown['starting_score']}")
    for severity, points in sorted(
        breakdown["deductions_by_severity"].items()
    ):
        lines.append(f"  {severity} deductions: -{points}")
    lines.append(f"  Courtesy bonus:    +{breakdown['positive_bonus']}")
    lines.append(f"  Final score:       {breakdown['final_score']}")
    lines.append("")

    if scorecard["coaching"]:
        lines.append("Coaching:")
        lines.extend(f"  - {tip}" for tip in scorecard["coaching"])
    else:
        lines.append("Coaching: none needed, keep it up.")
    return "\n".join(lines)


def summarise_batch(entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate per-file audit entries into a batch summary.

    Each entry is expected to carry ``file``, ``score``, ``grade``,
    ``flags`` (the full flag list) and ``disclosures`` (the evidence
    dict), as produced by the CLI batch mode.
    """
    if not entries:
        return {
            "files_audited": 0,
            "average_score": 0.0,
            "grade_distribution": {},
            "flag_counts": {},
            "disclosure_miss_counts": {},
            "best_file": None,
            "worst_file": None,
        }

    scores = [entry["score"] for entry in entries]
    grade_distribution = Counter(entry["grade"] for entry in entries)
    flag_counts: Counter[str] = Counter()
    disclosure_miss_counts: Counter[str] = Counter()
    for entry in entries:
        for flag in entry["flags"]:
            flag_counts[flag["type"]] += 1
        for name, evidence in entry["disclosures"].items():
            if not evidence["disclosed"]:
                disclosure_miss_counts[name] += 1

    best = max(entries, key=lambda entry: entry["score"])
    worst = min(entries, key=lambda entry: entry["score"])
    return {
        "files_audited": len(entries),
        "average_score": round(sum(scores) / len(scores), 1),
        "grade_distribution": dict(sorted(grade_distribution.items())),
        "flag_counts": dict(flag_counts.most_common()),
        "disclosure_miss_counts": dict(disclosure_miss_counts.most_common()),
        "best_file": {"file": best["file"], "score": best["score"]},
        "worst_file": {"file": worst["file"], "score": worst["score"]},
    }


def format_batch_text(batch: dict[str, Any]) -> str:
    """Render a batch result (per-file rows plus summary) as text."""
    summary = batch["summary"]
    lines: list[str] = []
    lines.append("=" * 60)
    lines.append(f"Batch Call QA Report: {batch['directory']}")
    lines.append("=" * 60)
    for entry in batch["files"]:
        lines.append(
            f"{entry['file']:<30} score {entry['score']:>3}  "
            f"grade {entry['grade']}  flags {len(entry['flags'])}"
        )
    lines.append("")
    lines.append(f"Files audited: {summary['files_audited']}")
    lines.append(f"Average score: {summary['average_score']}")
    if summary["grade_distribution"]:
        grades = ", ".join(
            f"{grade}: {count}"
            for grade, count in summary["grade_distribution"].items()
        )
        lines.append(f"Grades: {grades}")
    if summary["flag_counts"]:
        lines.append("Flag counts:")
        lines.extend(
            f"  {flag_type}: {count}"
            for flag_type, count in summary["flag_counts"].items()
        )
    if summary["disclosure_miss_counts"]:
        lines.append("Most-missed disclosures:")
        lines.extend(
            f"  {name}: missed in {count} call(s)"
            for name, count in summary["disclosure_miss_counts"].items()
        )
    if summary["best_file"]:
        lines.append(
            f"Best:  {summary['best_file']['file']} "
            f"({summary['best_file']['score']})"
        )
        lines.append(
            f"Worst: {summary['worst_file']['file']} "
            f"({summary['worst_file']['score']})"
        )
    return "\n".join(lines)
