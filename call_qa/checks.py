"""Quality and compliance checks over parsed call turns.

Each check returns plain dicts so the whole audit result can be
serialised to JSON without any custom encoder.  A *flag* is a dict
with at least ``type`` and ``severity`` keys; most flags also carry
the ``time`` and ``speaker`` they relate to and a short ``message``.

The timing checks are heuristics, not measurements: transcripts only
record when each turn *started*, so speaking time is estimated from
word count at a typical conversational pace and silence is whatever
is left between turns.  The constants below document the thresholds.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from .lexicon import (
    DEVANAGARI_MARKERS,
    DISCLOSURE_DEFINITIONS,
    LANGUAGE_MARKERS,
    NEGATIVE,
    SENTIMENT_NEGATIVE,
    SENTIMENT_POSITIVE,
)
from .parser import Turn, timestamp_to_seconds, word_count

# A disclosure that is expected early (introduction, recording
# notice, purpose) counts as late when it first appears after this
# many seconds into the call.
EARLY_DISCLOSURE_DEADLINE_SECONDS = 30

# Estimated speaking pace used to turn word counts into durations.
WORDS_PER_SECOND = 2.5

# Estimated silence longer than this between turns is flagged.
LONG_SILENCE_SECONDS = 15
VERY_LONG_SILENCE_SECONDS = 30

# The agent dominating more than this share of all words spoken is
# flagged, provided the call is long enough for the ratio to mean
# anything.
AGENT_TALK_RATIO_LIMIT = 0.80
MIN_WORDS_FOR_TALK_RATIO = 15

# A new turn starting this soon after a long previous turn suggests
# the previous speaker was cut off.
INTERRUPTION_GAP_SECONDS = 2
INTERRUPTION_MIN_PREVIOUS_WORDS = 12


def _first_match(patterns: Any, text: str) -> str | None:
    """Return the first pattern that matches ``text``, or None."""
    for pattern in patterns:
        if re.search(pattern, text, re.IGNORECASE):
            return pattern
    return None


def _all_matches(patterns: Any, text: str) -> list[str]:
    """Return every pattern that matches ``text``."""
    return [
        pattern
        for pattern in patterns
        if re.search(pattern, text, re.IGNORECASE)
    ]


def disclosure_evidence(turns: list[Turn]) -> dict[str, dict[str, Any]]:
    """Find the first evidence of each disclosure in the agent's turns.

    Returns a dict keyed by disclosure name.  Each value records
    whether the disclosure was made, its severity, and - when it was
    made - the timestamp, turn index and an excerpt of the first
    mention, so a reviewer can jump straight to the evidence.
    """
    evidence: dict[str, dict[str, Any]] = {}
    agent_turns = [
        (index, turn)
        for index, turn in enumerate(turns)
        if turn["speaker"] == "Agent"
    ]
    for definition in DISCLOSURE_DEFINITIONS:
        entry: dict[str, Any] = {
            "label": definition.label,
            "severity": definition.severity,
            "disclosed": False,
            "first_time": None,
            "turn_index": None,
            "excerpt": None,
        }
        for index, turn in agent_turns:
            if _first_match(definition.patterns, turn["text"]):
                entry["disclosed"] = True
                entry["first_time"] = turn["time"]
                entry["turn_index"] = index
                entry["excerpt"] = turn["text"]
                break
        evidence[definition.name] = entry
    return evidence


def check_disclosures(
    turns: list[Turn],
    evidence: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Flag disclosures that were skipped or made too late."""
    flags: list[dict[str, Any]] = []
    for definition in DISCLOSURE_DEFINITIONS:
        entry = evidence[definition.name]
        if not entry["disclosed"]:
            flags.append(
                {
                    "type": "skipped_disclosure",
                    "disclosure": definition.name,
                    "label": definition.label,
                    "severity": definition.severity,
                    "message": (
                        f"Agent never made the disclosure: "
                        f"{definition.label}."
                    ),
                }
            )
            continue
        if definition.expected_early:
            first_seconds = timestamp_to_seconds(entry["first_time"])
            if first_seconds > EARLY_DISCLOSURE_DEADLINE_SECONDS:
                flags.append(
                    {
                        "type": "late_disclosure",
                        "disclosure": definition.name,
                        "label": definition.label,
                        "severity": "minor",
                        "time": entry["first_time"],
                        "speaker": "Agent",
                        "message": (
                            f"{definition.label} first mentioned at "
                            f"{entry['first_time']}, after the "
                            f"{EARLY_DISCLOSURE_DEADLINE_SECONDS}s "
                            f"opening window."
                        ),
                    }
                )
    return flags


def check_negative_language(turns: list[Turn]) -> list[dict[str, Any]]:
    """Flag abusive or dismissive phrases, one flag per turn.

    The matched patterns are listed on the flag so a reviewer can
    see exactly which phrase triggered it.  Agent use is critical;
    customer use is recorded as minor because it describes the call
    rather than the agent's conduct.
    """
    flags: list[dict[str, Any]] = []
    for turn in turns:
        matched = _all_matches(NEGATIVE, turn["text"])
        if not matched:
            continue
        severity = "critical" if turn["speaker"] == "Agent" else "minor"
        flags.append(
            {
                "type": "negative_language",
                "severity": severity,
                "time": turn["time"],
                "speaker": turn["speaker"],
                "text": turn["text"],
                "matched": matched,
                "message": (
                    f"{turn['speaker']} used negative language at "
                    f"{turn['time']}."
                ),
            }
        )
    return flags


def sentiment_for_text(text: str) -> dict[str, Any]:
    """Score the tone of one piece of text from keyword counts.

    The score is simply positive hits minus negative hits; the label
    is ``"positive"``, ``"negative"`` or ``"neutral"``.
    """
    positive_hits = len(_all_matches(SENTIMENT_POSITIVE, text))
    negative_hits = len(_all_matches(SENTIMENT_NEGATIVE, text))
    score = positive_hits - negative_hits
    if score > 0:
        label = "positive"
    elif score < 0:
        label = "negative"
    else:
        label = "neutral"
    return {
        "score": score,
        "label": label,
        "positive_hits": positive_hits,
        "negative_hits": negative_hits,
    }


def analyse_sentiment(turns: list[Turn]) -> list[dict[str, Any]]:
    """Return a sentiment entry for every turn, in order."""
    entries: list[dict[str, Any]] = []
    for index, turn in enumerate(turns):
        entry = sentiment_for_text(turn["text"])
        entry.update(
            {
                "turn_index": index,
                "time": turn["time"],
                "speaker": turn["speaker"],
            }
        )
        entries.append(entry)
    return entries


def detect_language(text: str) -> dict[str, Any]:
    """Guess the language of one turn from marker words.

    Roman-script Marathi, Hindi and English marker words are counted,
    along with a few Devanagari markers.  The language with the most
    hits wins; a turn with no marker at all is ``"unknown"``.  The
    per-language hit counts are returned so the guess is auditable.
    """
    lowered = text.lower()
    words = re.findall(r"[a-z']+", lowered)
    word_set = Counter(words)
    scores: dict[str, int] = {}
    for language, markers in LANGUAGE_MARKERS.items():
        scores[language] = sum(word_set[marker] for marker in markers)
    for language, markers in DEVANAGARI_MARKERS.items():
        scores[language] = scores.get(language, 0) + sum(
            text.count(marker) for marker in markers
        )
    best_language = max(scores, key=lambda name: scores[name])
    if scores[best_language] == 0:
        best_language = "unknown"
    return {"language": best_language, "scores": scores}


def analyse_languages(turns: list[Turn]) -> dict[str, Any]:
    """Detect the language of every turn and summarise the call.

    The summary counts turns per language and names the dominant
    language of the whole call (``"unknown"`` for an empty call).
    """
    per_turn: list[dict[str, Any]] = []
    counts: Counter[str] = Counter()
    for index, turn in enumerate(turns):
        detected = detect_language(turn["text"])
        counts[detected["language"]] += 1
        per_turn.append(
            {
                "turn_index": index,
                "time": turn["time"],
                "speaker": turn["speaker"],
                "language": detected["language"],
                "scores": detected["scores"],
            }
        )
    dominant = "unknown"
    known = {name: count for name, count in counts.items() if name != "unknown"}
    if known:
        dominant = max(known, key=lambda name: known[name])
    return {
        "per_turn": per_turn,
        "turn_counts": dict(counts),
        "dominant_language": dominant,
    }


def estimated_speech_seconds(turn: Turn) -> float:
    """Estimate how long a turn took to say, from its word count."""
    return word_count(turn["text"]) / WORDS_PER_SECOND


def talk_metrics(turns: list[Turn]) -> dict[str, Any]:
    """Compute talk ratio, duration, silence gaps and interruptions.

    ``gaps`` lists every inter-turn gap with the estimated silence
    (gap minus the previous turn's estimated speaking time, floored
    at zero).  ``interruptions`` lists turns that started almost
    immediately after a long turn by the other speaker, or where the
    previous turn ends with a cut-off marker such as ``--``.
    """
    agent_words = sum(
        word_count(turn["text"]) for turn in turns if turn["speaker"] == "Agent"
    )
    customer_words = sum(
        word_count(turn["text"])
        for turn in turns
        if turn["speaker"] == "Customer"
    )
    total_words = agent_words + customer_words
    agent_ratio = agent_words / total_words if total_words else 0.0

    gaps: list[dict[str, Any]] = []
    interruptions: list[dict[str, Any]] = []
    for previous, current in zip(turns, turns[1:]):
        start_gap = timestamp_to_seconds(current["time"]) - timestamp_to_seconds(
            previous["time"]
        )
        silence = max(0.0, start_gap - estimated_speech_seconds(previous))
        gaps.append(
            {
                "after_time": previous["time"],
                "before_time": current["time"],
                "gap_seconds": start_gap,
                "estimated_silence_seconds": round(silence, 1),
            }
        )
        cut_off_marker = previous["text"].rstrip().endswith(("--", "—", "..."))
        started_too_soon = (
            current["speaker"] != previous["speaker"]
            and 0 <= start_gap <= INTERRUPTION_GAP_SECONDS
            and word_count(previous["text"]) >= INTERRUPTION_MIN_PREVIOUS_WORDS
        )
        if cut_off_marker or started_too_soon:
            interruptions.append(
                {
                    "time": current["time"],
                    "speaker": current["speaker"],
                    "interrupted_speaker": previous["speaker"],
                    "gap_seconds": start_gap,
                }
            )

    duration = 0
    if turns:
        duration = timestamp_to_seconds(turns[-1]["time"]) - timestamp_to_seconds(
            turns[0]["time"]
        )
    longest_silence = max(
        (gap["estimated_silence_seconds"] for gap in gaps), default=0.0
    )
    return {
        "agent_words": agent_words,
        "customer_words": customer_words,
        "total_words": total_words,
        "agent_talk_ratio": round(agent_ratio, 3),
        "customer_talk_ratio": round(1.0 - agent_ratio, 3) if total_words else 0.0,
        "duration_seconds": max(0, duration),
        "gaps": gaps,
        "longest_silence_seconds": longest_silence,
        "interruptions": interruptions,
    }


def check_talk_balance(metrics: dict[str, Any]) -> list[dict[str, Any]]:
    """Flag an agent who dominates the conversation."""
    if metrics["total_words"] < MIN_WORDS_FOR_TALK_RATIO:
        return []
    if metrics["agent_talk_ratio"] <= AGENT_TALK_RATIO_LIMIT:
        return []
    percent = round(metrics["agent_talk_ratio"] * 100)
    return [
        {
            "type": "talk_ratio_imbalance",
            "severity": "major",
            "message": (
                f"Agent spoke {percent}% of all words "
                f"(limit {round(AGENT_TALK_RATIO_LIMIT * 100)}%)."
            ),
        }
    ]


def check_silence(metrics: dict[str, Any]) -> list[dict[str, Any]]:
    """Flag long stretches of estimated dead air between turns."""
    flags: list[dict[str, Any]] = []
    for gap in metrics["gaps"]:
        silence = gap["estimated_silence_seconds"]
        if silence <= LONG_SILENCE_SECONDS:
            continue
        severity = "major" if silence > VERY_LONG_SILENCE_SECONDS else "minor"
        flags.append(
            {
                "type": "long_silence",
                "severity": severity,
                "time": gap["before_time"],
                "message": (
                    f"Estimated {silence:.0f}s of silence before "
                    f"{gap['before_time']}."
                ),
            }
        )
    return flags


def check_interruptions(metrics: dict[str, Any]) -> list[dict[str, Any]]:
    """Flag probable interruptions of the customer by the agent.

    Only agent interruptions are flagged; a customer cutting in is
    recorded in the metrics but is not held against the agent.
    """
    flags: list[dict[str, Any]] = []
    for interruption in metrics["interruptions"]:
        if interruption["speaker"] != "Agent":
            continue
        flags.append(
            {
                "type": "possible_interruption",
                "severity": "major",
                "time": interruption["time"],
                "speaker": "Agent",
                "message": (
                    f"Agent appears to interrupt the customer at "
                    f"{interruption['time']}."
                ),
            }
        )
    return flags


def run_checks(turns: list[Turn]) -> dict[str, Any]:
    """Run every check and bundle the results for scoring/reporting."""
    evidence = disclosure_evidence(turns)
    metrics = talk_metrics(turns)
    flags: list[dict[str, Any]] = []
    flags.extend(check_disclosures(turns, evidence))
    flags.extend(check_negative_language(turns))
    flags.extend(check_talk_balance(metrics))
    flags.extend(check_silence(metrics))
    flags.extend(check_interruptions(metrics))
    return {
        "flags": flags,
        "disclosures": evidence,
        "metrics": metrics,
        "sentiment": analyse_sentiment(turns),
        "languages": analyse_languages(turns),
    }
