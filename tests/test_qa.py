"""Tests for the call QA auditor.

Run from the project root with:
    python3 -m unittest discover -s tests -v
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from call_qa.checks import detect_language, sentiment_for_text
from call_qa.cli import audit_directory
from call_qa.parser import seconds_to_timestamp, timestamp_to_seconds
from call_qa.report import format_batch_text, format_text_report
from call_qa.scoring import grade_for_score
from qa import DISCLOSURES, audit, parse

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def read_sample(name):
    return (PROJECT_ROOT / "samples" / name).read_text(encoding="utf-8")


class TestSamples(unittest.TestCase):
    def test_good_sample_has_no_flags_and_high_score(self):
        result = audit(read_sample("call.txt"))
        self.assertEqual(result["flags"], [])
        self.assertGreaterEqual(result["scorecard"]["score"], 85)
        self.assertEqual(result["scorecard"]["grade"], "A")

    def test_bad_sample_flags_skipped_disclosure_and_negative_language(self):
        result = audit(read_sample("bad_call.txt"))
        flag_types = {flag["type"] for flag in result["flags"]}
        self.assertIn("skipped_disclosure", flag_types)
        self.assertIn("negative_language", flag_types)
        self.assertLess(result["scorecard"]["score"], 50)

    def test_good_sample_covers_every_disclosure(self):
        result = audit(read_sample("call.txt"))
        for name, evidence in result["disclosures"].items():
            self.assertTrue(evidence["disclosed"], name)
            self.assertIsNotNone(evidence["first_time"], name)


class TestParser(unittest.TestCase):
    def test_graahak_is_customer(self):
        self.assertEqual(parse("[01:02] Graahak: Ho")[0]["speaker"], "Customer")

    def test_agent_and_customer_turns(self):
        turns = parse("[00:01] Agent: Namaskar\n[00:05] Customer: Ho")
        self.assertEqual([turn["speaker"] for turn in turns], ["Agent", "Customer"])
        self.assertEqual(turns[0]["time"], "00:01")
        self.assertEqual(turns[0]["text"], "Namaskar")

    def test_brackets_optional_and_hours_supported(self):
        turns = parse("01:02:03 Agent: Hello")
        self.assertEqual(turns[0]["time"], "01:02:03")

    def test_continuation_line_joins_previous_turn(self):
        turns = parse("[00:01] Agent: Namaskar,\nmi Rahul boltoy.")
        self.assertEqual(len(turns), 1)
        self.assertIn("mi Rahul boltoy", turns[0]["text"])

    def test_empty_transcript(self):
        self.assertEqual(parse(""), [])
        result = audit("")
        self.assertEqual(result["scorecard"]["agent_turns"], 0)

    def test_timestamp_conversion_round_trip(self):
        self.assertEqual(timestamp_to_seconds("01:30"), 90)
        self.assertEqual(timestamp_to_seconds("01:00:00"), 3600)
        self.assertEqual(seconds_to_timestamp(90), "01:30")
        self.assertEqual(timestamp_to_seconds("nonsense"), 0)


class TestDisclosures(unittest.TestCase):
    def test_all_eight_disclosures_defined(self):
        self.assertEqual(len(DISCLOSURES), 8)
        for name in (
            "identity_intro",
            "purpose_of_call",
            "callback_number",
            "data_privacy",
            "price_disclosed",
            "recording_notice",
            "terms_disclosed",
            "consent_asked",
        ):
            self.assertIn(name, DISCLOSURES)

    def test_evidence_records_first_mention_timestamp(self):
        text = (
            "[00:05] Agent: Namaskar, mi Rahul boltoy.\n"
            "[00:40] Agent: He call record hot ahe."
        )
        result = audit(text)
        evidence = result["disclosures"]["recording_notice"]
        self.assertTrue(evidence["disclosed"])
        self.assertEqual(evidence["first_time"], "00:40")
        self.assertIn("record", evidence["excerpt"])

    def test_late_recording_notice_is_flagged(self):
        text = (
            "[00:05] Agent: Namaskar, mi Rahul boltoy.\n"
            "[00:40] Agent: He call record hot ahe."
        )
        flag_types = {flag["type"] for flag in audit(text)["flags"]}
        self.assertIn("late_disclosure", flag_types)

    def test_customer_words_do_not_count_as_disclosure(self):
        text = "[00:05] Customer: Kimmat kay ahe, refund milel ka?"
        result = audit(text)
        self.assertFalse(result["disclosures"]["price_disclosed"]["disclosed"])

    def test_callback_number_detected_from_phone_number(self):
        text = "[00:05] Agent: Kahi asel tar 9876543210 var call kara."
        result = audit(text)
        self.assertTrue(result["disclosures"]["callback_number"]["disclosed"])

    def test_skipped_disclosure_flag_has_severity(self):
        result = audit("[00:01] Agent: Plan ghe.")
        skipped = [
            flag for flag in result["flags"] if flag["type"] == "skipped_disclosure"
        ]
        severities = {flag["disclosure"]: flag["severity"] for flag in skipped}
        self.assertEqual(severities["recording_notice"], "critical")
        self.assertEqual(severities["callback_number"], "minor")


class TestTimingChecks(unittest.TestCase):
    def test_agent_dominating_talk_ratio_is_flagged(self):
        agent_line = " ".join(["mahiti"] * 40)
        text = (
            f"[00:01] Agent: {agent_line}\n"
            "[00:30] Customer: Ho.\n"
            f"[00:35] Agent: {agent_line}"
        )
        flag_types = {flag["type"] for flag in audit(text)["flags"]}
        self.assertIn("talk_ratio_imbalance", flag_types)

    def test_long_silence_is_flagged(self):
        text = "[00:01] Agent: Namaskar.\n[01:30] Customer: Ho, sanga."
        result = audit(text)
        flag_types = {flag["type"] for flag in result["flags"]}
        self.assertIn("long_silence", flag_types)
        self.assertGreater(result["metrics"]["longest_silence_seconds"], 15)

    def test_possible_interruption_is_flagged(self):
        long_customer_line = " ".join(["mala"] * 15)
        text = (
            f"[00:10] Customer: {long_customer_line}\n"
            "[00:11] Agent: Thamba, mi sangto."
        )
        flag_types = {flag["type"] for flag in audit(text)["flags"]}
        self.assertIn("possible_interruption", flag_types)

    def test_metrics_report_talk_ratio_and_duration(self):
        result = audit(read_sample("call.txt"))
        metrics = result["metrics"]
        self.assertGreater(metrics["agent_talk_ratio"], 0.3)
        self.assertLess(metrics["agent_talk_ratio"], 0.8)
        self.assertEqual(metrics["duration_seconds"], 90)


class TestLanguageAndSentiment(unittest.TestCase):
    def test_marathi_detection(self):
        detected = detect_language("Tumhi mala sanga, mahiti pahije ahe")
        self.assertEqual(detected["language"], "marathi")

    def test_hindi_detection(self):
        detected = detect_language("Aap mujhe bataiye, aapka naam kya hai")
        self.assertEqual(detected["language"], "hindi")

    def test_english_detection(self):
        detected = detect_language("Hello, thank you for your time today")
        self.assertEqual(detected["language"], "english")

    def test_unknown_language(self):
        self.assertEqual(detect_language("Ho.")["language"], "unknown")

    def test_dominant_language_of_good_sample(self):
        result = audit(read_sample("call.txt"))
        self.assertEqual(result["languages"]["dominant_language"], "marathi")
        self.assertEqual(len(result["languages"]["per_turn"]), 12)

    def test_sentiment_labels(self):
        positive = sentiment_for_text("Dhanyavaad, changla ahe")
        self.assertEqual(positive["label"], "positive")
        negative = sentiment_for_text("Mala tras ahe, complaint ahe")
        self.assertEqual(negative["label"], "negative")
        self.assertEqual(sentiment_for_text("Ho sanga")["label"], "neutral")

    def test_sentiment_reported_per_turn(self):
        result = audit(read_sample("call.txt"))
        self.assertEqual(len(result["sentiment"]), len(result["turns"]))


class TestScoring(unittest.TestCase):
    def test_grade_thresholds(self):
        self.assertEqual(grade_for_score(85), "A")
        self.assertEqual(grade_for_score(70), "B")
        self.assertEqual(grade_for_score(50), "C")
        self.assertEqual(grade_for_score(49), "D")

    def test_breakdown_adds_up(self):
        result = audit(read_sample("bad_call.txt"))
        breakdown = result["scorecard"]["breakdown"]
        expected = max(
            0,
            min(
                100,
                breakdown["starting_score"]
                - breakdown["total_deductions"]
                + breakdown["positive_bonus"],
            ),
        )
        self.assertEqual(breakdown["final_score"], expected)
        self.assertEqual(result["scorecard"]["score"], expected)

    def test_coaching_tips_mapped_to_flags(self):
        result = audit(read_sample("bad_call.txt"))
        coaching = result["scorecard"]["coaching"]
        self.assertTrue(any("recording_notice" in tip for tip in coaching))
        self.assertTrue(any("negative" in tip.lower() for tip in coaching))

    def test_score_never_below_zero(self):
        text = "[00:01] Agent: Chup, faltu, murkh, bewakoof."
        self.assertGreaterEqual(audit(text)["scorecard"]["score"], 0)


class TestBatchAndReports(unittest.TestCase):
    def test_batch_mode_aggregates_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "good.txt").write_text(read_sample("call.txt"), encoding="utf-8")
            Path(tmp, "bad.txt").write_text(
                read_sample("bad_call.txt"), encoding="utf-8"
            )
            Path(tmp, "notes.md").write_text("ignored", encoding="utf-8")
            batch = audit_directory(Path(tmp))
        summary = batch["summary"]
        self.assertEqual(summary["files_audited"], 2)
        self.assertEqual(summary["best_file"]["file"], "good.txt")
        self.assertEqual(summary["worst_file"]["file"], "bad.txt")
        self.assertIn("skipped_disclosure", summary["flag_counts"])
        self.assertIn("recording_notice", summary["disclosure_miss_counts"])

    def test_text_report_mentions_score_and_disclosures(self):
        report = format_text_report(audit(read_sample("call.txt")))
        self.assertIn("Score:", report)
        self.assertIn("Recording notice", report)
        self.assertIn("Flags: none", report)

    def test_batch_text_report(self):
        batch = audit_directory(PROJECT_ROOT / "samples")
        report = format_batch_text(batch)
        self.assertIn("Files audited: 2", report)
        self.assertIn("Average score:", report)


class TestCommandLine(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, "main.py", *args],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            check=True,
        )

    def test_cli_json_is_default(self):
        output = self.run_cli("samples/call.txt").stdout
        result = json.loads(output)
        self.assertEqual(result["flags"], [])
        self.assertGreaterEqual(result["scorecard"]["score"], 85)

    def test_cli_text_format(self):
        output = self.run_cli("samples/bad_call.txt", "--format", "text").stdout
        self.assertIn("Call QA Scorecard", output)
        self.assertIn("negative_language", output)

    def test_cli_batch_directory_json(self):
        output = self.run_cli("samples").stdout
        batch = json.loads(output)
        self.assertEqual(batch["summary"]["files_audited"], 2)

    def test_cli_missing_file_errors(self):
        completed = subprocess.run(
            [sys.executable, "main.py", "samples/nope.txt"],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(completed.returncode, 2)


if __name__ == "__main__":
    unittest.main()
