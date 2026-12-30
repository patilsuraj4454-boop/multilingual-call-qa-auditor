import unittest
from pathlib import Path

from call_qa import audit, classify_text

ROOT = Path(__file__).resolve().parent.parent


class TestMl(unittest.TestCase):
    def test_sentiment_positive_marathi(self):
        result = classify_text("dhanyavad khup changla ahe")
        self.assertEqual(result["sentiment"]["label"], "positive")
        self.assertEqual(result["language"]["label"], "marathi")

    def test_sentiment_negative_hindi(self):
        result = classify_text("bahut bura hai gussa aa raha hai")
        self.assertEqual(result["sentiment"]["label"], "negative")
        self.assertEqual(result["language"]["label"], "hindi")

    def test_english_neutral(self):
        result = classify_text("please tell me the price and delivery date")
        self.assertEqual(result["language"]["label"], "english")

    def test_devanagari(self):
        result = classify_text("धन्यवाद मला किंमत सांगा")
        self.assertEqual(result["language"]["label"], "marathi")

    def test_audit_includes_ml(self):
        result = audit((ROOT / "samples/call.txt").read_text())
        self.assertIn("ml", result)
        self.assertTrue(0 <= result["ml"]["predicted_score"] <= 100)
        self.assertEqual(len(result["ml"]["per_turn"]), len(result["turns"]))
        self.assertGreaterEqual(
            result["ml"]["models"]["sentiment"]["training_accuracy"], 0.8
        )

    def test_bad_call_predicted_lower(self):
        good = audit((ROOT / "samples/call.txt").read_text())
        bad = audit((ROOT / "samples/bad_call.txt").read_text())
        self.assertLess(bad["ml"]["predicted_score"], good["ml"]["predicted_score"])


if __name__ == "__main__":
    unittest.main()
