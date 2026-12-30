"""Local machine-learning helpers for call QA.

Three small standard-library models trained in-process on bundled
labelled examples:

* Multinomial Naive Bayes sentiment (positive / neutral / negative)
  over Roman-script Marathi, Hindi and English call language.
* Multinomial Naive Bayes language identification (english / hindi /
  marathi), including Devanagari script cues.
* Ridge linear regression predicting the QA score from call features
  (disclosure coverage, talk ratio, sentiment, silence, flags), so a
  predicted-vs-actual gap can flag unusual scoring.

No network calls and no third-party packages are involved.
"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from typing import Any

_TOKEN = re.compile(r"[a-z]+|[\u0900-\u097F]+")


def tokenize(text: str) -> list[str]:
    return _TOKEN.findall(str(text or "").lower())


# ------------------------------------------------------------- Naive Bayes


class NaiveBayes:
    """Multinomial Naive Bayes with Laplace smoothing."""

    def __init__(self, training: list[tuple[str, str]], alpha: float = 1.0) -> None:
        self.alpha = alpha
        self.class_counts: Counter[str] = Counter()
        self.word_counts: dict[str, Counter[str]] = defaultdict(Counter)
        self.vocabulary: set[str] = set()
        for text, label in training:
            self.class_counts[label] += 1
            tokens = tokenize(text)
            self.word_counts[label].update(tokens)
            self.vocabulary.update(tokens)
        self.total = sum(self.class_counts.values())
        self.class_totals = {
            label: sum(counts.values()) for label, counts in self.word_counts.items()
        }

    def predict(self, text: str) -> dict[str, Any]:
        tokens = tokenize(text)
        vocab_size = max(len(self.vocabulary), 1)
        log_scores: dict[str, float] = {}
        for label, class_count in self.class_counts.items():
            score = math.log(class_count / self.total)
            denominator = self.class_totals[label] + self.alpha * vocab_size
            counts = self.word_counts[label]
            for token in tokens:
                score += math.log((counts.get(token, 0) + self.alpha) / denominator)
            log_scores[label] = score
        # Softmax over log scores for readable probabilities.
        peak = max(log_scores.values()) if log_scores else 0.0
        weights = {label: math.exp(score - peak) for label, score in log_scores.items()}
        total_weight = sum(weights.values()) or 1.0
        probabilities = {
            label: round(weight / total_weight, 4)
            for label, weight in sorted(weights.items(), key=lambda kv: -kv[1])
        }
        label = max(probabilities, key=probabilities.get) if probabilities else "neutral"
        return {
            "label": label,
            "confidence": probabilities.get(label, 0.0),
            "probabilities": probabilities,
        }

    def accuracy(self, training: list[tuple[str, str]]) -> float:
        if not training:
            return 0.0
        correct = sum(1 for text, label in training if self.predict(text)["label"] == label)
        return round(correct / len(training), 4)


_SENTIMENT_TRAINING: list[tuple[str, str]] = [
    ("thank you very good service happy", "positive"),
    ("dhanyavad khup changla ahe samadhan", "positive"),
    ("bahut badhiya dhanyavaad khush hu", "positive"),
    ("great offer I am interested please proceed", "positive"),
    ("mast ahe mala avadle pudhe ja", "positive"),
    ("accha hai mujhe pasand aaya aage badho", "positive"),
    ("excellent support solved my problem thanks", "positive"),
    ("khup upyogi mahiti dili dhanyavad", "positive"),
    ("this is bad worst service angry", "negative"),
    ("khup vait ahe raag aala takrar", "negative"),
    ("bahut bura hai gussa aa raha hai shikayat", "negative"),
    ("not interested stop calling again and again", "negative"),
    ("nako mala tras deu naka phone karu naka", "negative"),
    ("mujhe nahi chahiye pareshan mat karo", "negative"),
    ("fraud cheating money lost complaint", "negative"),
    ("fasavnuk ahe paise gele takrar karen", "negative"),
    ("what is the price tell me details", "neutral"),
    ("kimmat kiti ahe mahiti sanga", "neutral"),
    ("keemat kitni hai jankari batao", "neutral"),
    ("when will delivery happen date", "neutral"),
    ("delivery kadhi hoil tarikh sanga", "neutral"),
    ("delivery kab hogi tarikh batao", "neutral"),
    ("okay noted send documents", "neutral"),
    ("thik ahe kagda pathva", "neutral"),
    ("theek hai kagaz bhejo", "neutral"),
    ("धन्यवाद खूप छान सेवा", "positive"),
    ("बहुत अच्छा धन्यवाद खुश हूं", "positive"),
    ("खूप वाईट आहे राग आला", "negative"),
    ("बहुत बुरा है गुस्सा आया", "negative"),
    ("किंमत किती आहे माहिती सांगा", "neutral"),
    ("कीमत कितनी है जानकारी बताओ", "neutral"),
]

_LANGUAGE_TRAINING: list[tuple[str, str]] = [
    ("thank you please tell me the price and delivery date", "english"),
    ("your order is confirmed we will send the documents", "english"),
    ("this call is recorded for quality purposes", "english"),
    ("dhanyavad mala kimmat ani delivery kadhi sanga", "marathi"),
    ("tumcha order confirm zala ahe kagda pathavto", "marathi"),
    ("ha call quality sathi record hoto ahe", "marathi"),
    ("khup changla ahe mala avadle pudhe kay", "marathi"),
    ("dhanyavaad mujhe keemat aur delivery kab batao", "hindi"),
    ("aapka order confirm ho gaya hai kagaz bhejta hu", "hindi"),
    ("yeh call quality ke liye record ho rahi hai", "hindi"),
    ("bahut accha hai mujhe pasand aaya aage kya", "hindi"),
    ("धन्यवाद मला किंमत सांगा डिलिव्हरी कधी होईल", "marathi"),
    ("तुमचा ऑर्डर कन्फर्म झाला आहे", "marathi"),
    ("धन्यवाद मुझे कीमत बताओ डिलीवरी कब होगी", "hindi"),
    ("आपका ऑर्डर कन्फर्म हो गया है", "hindi"),
]

_SENTIMENT_MODEL = NaiveBayes(_SENTIMENT_TRAINING)
_LANGUAGE_MODEL = NaiveBayes(_LANGUAGE_TRAINING)


def classify_text(text: str) -> dict[str, Any]:
    """Sentiment + language prediction for one utterance/transcript."""
    return {
        "sentiment": _SENTIMENT_MODEL.predict(text),
        "language": _LANGUAGE_MODEL.predict(text),
    }


# ------------------------------------------------------- score regression

# Features: disclosure_coverage, agent_talk_ratio, positive_share,
# negative_share, longest_silence_norm, flag_load, turn_count_norm.
_REGRESSION_TRAINING: list[tuple[list[float], float]] = [
    ([1.0, 0.55, 0.5, 0.0, 0.1, 0.0, 0.5], 98),
    ([1.0, 0.6, 0.4, 0.05, 0.2, 0.05, 0.6], 94),
    ([0.9, 0.5, 0.4, 0.05, 0.2, 0.1, 0.5], 90),
    ([0.8, 0.65, 0.3, 0.1, 0.3, 0.2, 0.5], 82),
    ([0.7, 0.7, 0.25, 0.15, 0.3, 0.3, 0.4], 74),
    ([0.6, 0.75, 0.2, 0.2, 0.4, 0.4, 0.4], 66),
    ([0.5, 0.8, 0.15, 0.3, 0.5, 0.5, 0.3], 55),
    ([0.4, 0.85, 0.1, 0.4, 0.6, 0.6, 0.3], 45),
    ([0.25, 0.9, 0.05, 0.5, 0.7, 0.8, 0.25], 32),
    ([0.1, 0.95, 0.0, 0.6, 0.8, 1.0, 0.2], 20),
    ([0.9, 0.45, 0.6, 0.0, 0.1, 0.1, 0.7], 92),
    ([0.75, 0.55, 0.35, 0.1, 0.25, 0.25, 0.6], 78),
    ([0.55, 0.6, 0.3, 0.2, 0.35, 0.35, 0.5], 68),
    ([0.35, 0.7, 0.1, 0.35, 0.55, 0.65, 0.35], 42),
    ([1.0, 0.5, 0.7, 0.0, 0.05, 0.0, 0.8], 100),
    ([0.65, 0.5, 0.45, 0.05, 0.2, 0.2, 0.55], 76),
]


def _solve_linear(matrix: list[list[float]], vector: list[float]) -> list[float]:
    """Gaussian elimination for small dense systems."""
    size = len(vector)
    rows = [row[:] + [vector[i]] for i, row in enumerate(matrix)]
    for col in range(size):
        pivot = max(range(col, size), key=lambda r: abs(rows[r][col]))
        if abs(rows[pivot][col]) < 1e-12:
            continue
        rows[col], rows[pivot] = rows[pivot], rows[col]
        divisor = rows[col][col]
        rows[col] = [value / divisor for value in rows[col]]
        for row_index in range(size):
            if row_index != col and rows[row_index][col]:
                factor = rows[row_index][col]
                rows[row_index] = [
                    value - factor * pivot_value
                    for value, pivot_value in zip(rows[row_index], rows[col])
                ]
    return [rows[i][size] for i in range(size)]


class RidgeRegression:
    """Ridge regression via normal equations (closed form)."""

    def __init__(self, training=_REGRESSION_TRAINING, penalty: float = 1.0) -> None:
        width = len(training[0][0]) + 1  # + bias term
        matrix = [[0.0] * width for _ in range(width)]
        vector = [0.0] * width
        for features, target in training:
            row = [1.0] + list(features)
            for i in range(width):
                vector[i] += row[i] * target
                for j in range(width):
                    matrix[i][j] += row[i] * row[j]
        for i in range(1, width):  # do not penalise the bias
            matrix[i][i] += penalty
        self.coefficients = _solve_linear(matrix, vector)
        self.training = training

    def predict(self, features: list[float]) -> float:
        row = [1.0] + list(features)
        value = sum(c * x for c, x in zip(self.coefficients, row))
        return max(0.0, min(100.0, value))

    def training_mae(self) -> float:
        errors = [abs(self.predict(f) - y) for f, y in self.training]
        return round(sum(errors) / len(errors), 2)


_REGRESSION_MODEL = RidgeRegression()


def score_features(audit_result: dict[str, Any]) -> tuple[list[float], dict[str, float]]:
    disclosures = audit_result.get("disclosures") or {}
    if isinstance(disclosures, dict):
        values = list(disclosures.values())
    else:
        values = list(disclosures)
    covered = 0
    for item in values:
        if isinstance(item, dict) and (
            item.get("disclosed") or item.get("mentioned") or item.get("found") or item.get("time") or item.get("timestamp")
        ):
            covered += 1
    coverage = covered / len(values) if values else 0.0

    metrics = audit_result.get("metrics") or {}
    talk_ratio = float(metrics.get("agent_talk_ratio") or 0.5)
    silence = min(float(metrics.get("longest_silence_seconds") or 0) / 30.0, 1.0)
    turns = audit_result.get("turns") or []
    sentiment = audit_result.get("sentiment") or []
    labels = [str(item.get("label", "")) for item in sentiment if isinstance(item, dict)]
    positive_share = labels.count("positive") / len(labels) if labels else 0.0
    negative_share = labels.count("negative") / len(labels) if labels else 0.0
    flags = audit_result.get("flags") or []
    flag_load = min(len(flags) / 10.0, 1.0)
    turn_norm = min(len(turns) / 24.0, 1.0)

    named = {
        "disclosure_coverage": round(coverage, 4),
        "agent_talk_ratio": round(talk_ratio, 4),
        "positive_share": round(positive_share, 4),
        "negative_share": round(negative_share, 4),
        "longest_silence_norm": round(silence, 4),
        "flag_load": round(flag_load, 4),
        "turn_count_norm": round(turn_norm, 4),
    }
    return list(named.values()), named


def analyse(audit_result: dict[str, Any], transcript: str = "") -> dict[str, Any]:
    """ML view of an audit: sentiment/language + predicted score."""
    text = transcript or " ".join(
        str(turn.get("text", "")) for turn in audit_result.get("turns") or []
    )
    classification = classify_text(text)
    per_turn = [
        {
            "turn_index": index,
            "speaker": turn.get("speaker"),
            **classify_text(str(turn.get("text", ""))),
        }
        for index, turn in enumerate(audit_result.get("turns") or [])
    ]
    features, named = score_features(audit_result)
    predicted = round(_REGRESSION_MODEL.predict(features), 1)
    actual = (audit_result.get("scorecard") or {}).get("score")
    return {
        "sentiment": classification["sentiment"],
        "language": classification["language"],
        "per_turn": per_turn,
        "predicted_score": predicted,
        "actual_score": actual,
        "score_gap": round(predicted - actual, 1) if isinstance(actual, (int, float)) else None,
        "features": named,
        "models": {
            "sentiment": {
                "type": "multinomial_naive_bayes",
                "training_examples": len(_SENTIMENT_TRAINING),
                "training_accuracy": _SENTIMENT_MODEL.accuracy(_SENTIMENT_TRAINING),
            },
            "language": {
                "type": "multinomial_naive_bayes",
                "training_examples": len(_LANGUAGE_TRAINING),
                "training_accuracy": _LANGUAGE_MODEL.accuracy(_LANGUAGE_TRAINING),
            },
            "score_regression": {
                "type": "ridge_regression",
                "training_examples": len(_REGRESSION_TRAINING),
                "training_mae": _REGRESSION_MODEL.training_mae(),
            },
        },
    }
