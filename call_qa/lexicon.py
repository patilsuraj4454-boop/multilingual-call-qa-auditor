"""Word lists and pattern definitions used by the call QA checks.

Everything language-specific lives in this module so that the checking
logic in :mod:`call_qa.checks` stays readable and so that a reviewer can
extend the vocabulary without touching any algorithm.

Transcripts are expected to be written mostly in Roman script, which is
how Marathi and Hindi are commonly typed in chat and in manual call
notes, so the patterns below cover Roman-script Marathi, Roman-script
Hindi, and English.  A small number of Devanagari markers are included
for language detection.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Disclosure:
    """One mandatory disclosure an agent is expected to make on a call.

    Attributes:
        name: Stable machine-readable identifier used in flags and in
            the evidence report, for example ``"price_disclosed"``.
        label: Human-readable name shown in reports and coaching tips.
        severity: How serious it is to skip this disclosure.  One of
            ``"critical"``, ``"major"`` or ``"minor"``; the scoring
            module turns the severity into a points deduction.
        patterns: Regular expressions (matched case-insensitively
            against the agent's turns) that count as evidence that the
            disclosure was made.
        expected_early: True when the disclosure should happen near the
            start of the call, such as the recording notice.  Late
            mentions of these raise a separate minor flag.
        coaching_tip: Advice shown to the agent when this disclosure
            is missing.
    """

    name: str
    label: str
    severity: str
    patterns: tuple[str, ...]
    expected_early: bool
    coaching_tip: str


DISCLOSURE_DEFINITIONS: tuple[Disclosure, ...] = (
    Disclosure(
        name="identity_intro",
        label="Identity / company introduction",
        severity="major",
        patterns=(
            r"\bmy name is\b",
            r"\bmajhe nav\b",
            r"\bmazha nav\b",
            r"\bmera naam\b",
            r"\bmi\s+\w+[, ]+.*\bboltoy\b",
            r"\bboltoy\b",
            r"\bbolat ahe\b",
            r"\bcalling from\b",
            r"\bspeaking from\b",
            r"\bmadhun bolat\b",
            r"\bse bol raha\b",
            r"\bse bol rahi\b",
        ),
        expected_early=True,
        coaching_tip=(
            "Open by giving your name and company, for example "
            "'Namaskar, mi Rahul, ABC Services madhun boltoy.'"
        ),
    ),
    Disclosure(
        name="recording_notice",
        label="Recording notice",
        severity="critical",
        patterns=(
            r"\brecord\b",
            r"\brecording\b",
            r"\bnondani\b",
            r"\brecord hot ahe\b",
            r"\brecord kele jat\b",
            r"\bquality sathi\b",
        ),
        expected_early=True,
        coaching_tip=(
            "Tell the customer in the first few seconds that the call "
            "is recorded for quality purposes."
        ),
    ),
    Disclosure(
        name="purpose_of_call",
        label="Purpose of the call",
        severity="minor",
        patterns=(
            r"\bpurpose of (this|the) call\b",
            r"\bcalling (about|regarding|to)\b",
            r"\bcall kela ahe\b",
            r"\bcall karnyache karan\b",
            r"\bmahiti denyasathi\b",
            r"\bbaddal mahiti\b",
            r"\bbaat karne ke liye\b",
            r"\bsandarbhat\b",
            r"\bregarding your\b",
        ),
        expected_early=True,
        coaching_tip=(
            "State why you are calling right after the introduction, "
            "so the customer knows what to expect."
        ),
    ),
    Disclosure(
        name="price_disclosed",
        label="Price disclosed",
        severity="major",
        patterns=(
            r"\bprice\b",
            r"\bkimmat\b",
            r"\bkimat\b",
            r"\bmulya\b",
            r"\bdaam\b",
            r"\brupaye\b",
            r"\brupees\b",
            r"₹",
            r"\brs\.?\s*\d",
            r"\bcharges?\b",
            r"\bfees?\b",
        ),
        expected_early=False,
        coaching_tip=(
            "Quote the full price clearly, including taxes and any "
            "one-time charges, before asking for consent."
        ),
    ),
    Disclosure(
        name="terms_disclosed",
        label="Terms and refund policy",
        severity="major",
        patterns=(
            r"\bterms\b",
            r"\bsharti\b",
            r"\bconditions?\b",
            r"\brefund\b",
            r"\bparatava\b",
            r"\bpolicy\b",
            r"\bcancellation\b",
            r"\bniyam\b",
        ),
        expected_early=False,
        coaching_tip=(
            "Summarise the key terms, the cancellation window and "
            "the refund policy before closing the sale."
        ),
    ),
    Disclosure(
        name="data_privacy",
        label="Data-privacy notice",
        severity="major",
        patterns=(
            r"\bprivacy\b",
            r"\bmahiti surakshit\b",
            r"\bdata surakshit\b",
            r"\bjankari surakshit\b",
            r"\bgopaniy\b",
            r"\bconfidential\b",
            r"\bdata protection\b",
            r"\byour (data|information) (is|will be) (safe|secure)\b",
        ),
        expected_early=False,
        coaching_tip=(
            "Reassure the customer that their personal information "
            "stays private and is used only for the stated purpose."
        ),
    ),
    Disclosure(
        name="callback_number",
        label="Callback number",
        severity="minor",
        patterns=(
            r"\b[6-9]\d{9}\b",
            r"\bcallback\b",
            r"\bparath call\b",
            r"\bcall kara\b",
            r"\bcall kijiye\b",
            r"\bsampark kara\b",
            r"\bcontact number\b",
            r"\btoll[ -]?free\b",
        ),
        expected_early=False,
        coaching_tip=(
            "Leave a callback number so the customer can reach you "
            "with questions after the call."
        ),
    ),
    Disclosure(
        name="consent_asked",
        label="Consent asked",
        severity="critical",
        patterns=(
            r"\bconsent\b",
            r"\bparvanagi\b",
            r"\bsammati\b",
            r"\banumati\b",
            r"\bpermission\b",
            r"\bmanzoori\b",
            r"\bchalel ka\b",
            r"\btheek hai\b",
            r"\bdo you agree\b",
            r"\bmanjur ahe ka\b",
        ),
        expected_early=False,
        coaching_tip=(
            "Ask for explicit consent before activating anything, "
            "for example 'Tumchi parvanagi asel tar chalu karu, "
            "chalel ka?'"
        ),
    ),
)

# Backwards-compatible mapping of disclosure name to its patterns.
DISCLOSURES: dict[str, list[str]] = {
    definition.name: list(definition.patterns)
    for definition in DISCLOSURE_DEFINITIONS
}

DISCLOSURE_BY_NAME: dict[str, Disclosure] = {
    definition.name: definition for definition in DISCLOSURE_DEFINITIONS
}

# Abusive or dismissive phrases.  A match in any turn raises a
# critical "negative_language" flag; when the agent says it, that is
# the most serious quality failure this tool reports.
NEGATIVE: list[str] = [
    r"\bbewakoof\b",
    r"\bmurkh\b",
    r"\bchup\b",
    r"\bshut up\b",
    r"\bfaltu\b",
    r"\bnalayak\b",
    r"\bidiot\b",
    r"\bstupid\b",
    r"\bbakwaas\b",
    r"\bbolu naka\b",
]

# Polite phrases.  Agent turns containing these earn a small scoring
# bonus and count towards positive sentiment.
POSITIVE: list[str] = [
    r"\bdhanyavaad\b",
    r"\bshukriya\b",
    r"\bthank(s| you)?\b",
    r"\bkripaya\b",
    r"\bplease\b",
    r"\bmadad\b",
    r"\bsahayya\b",
    r"\bnamaskar\b",
    r"\bnamaste\b",
]

# Broader sentiment vocabulary, used for the per-turn sentiment score.
# These words are not abusive, so they never raise a flag on their
# own; they only describe the tone of a turn.
SENTIMENT_POSITIVE: list[str] = POSITIVE + [
    r"\bchangla\b",
    r"\bchhan\b",
    r"\buttam\b",
    r"\bgreat\b",
    r"\bhappy\b",
    r"\bsamadhan\b",
    r"\bkhush\b",
    r"\bbarobar\b",
    r"\bperfect\b",
    r"\bexcellent\b",
]

SENTIMENT_NEGATIVE: list[str] = [
    r"\bproblem\b",
    r"\btras\b",
    r"\btakrar\b",
    r"\bcomplaint\b",
    r"\bnaraz\b",
    r"\brag\b",
    r"\bworst\b",
    r"\bbad\b",
    r"\bnako\b",
    r"\bnahi\b",
    r"\bdelay\b",
    r"\bushir\b",
    r"\bchuk\b",
    r"\bghalti\b",
]

# Marker words for the per-turn language guess.  Only words that are
# fairly distinctive of one language are listed; words shared by
# Marathi and Hindi (such as "ho" or "theek") are deliberately left
# out so they cannot swing the result.
LANGUAGE_MARKERS: dict[str, tuple[str, ...]] = {
    "marathi": (
        "ahe",
        "ahet",
        "tumhi",
        "tumcha",
        "tumchi",
        "mala",
        "sanga",
        "sangto",
        "nako",
        "chalel",
        "dhanyavaad",
        "kay",
        "kasa",
        "kuthe",
        "asel",
        "karu",
        "pudhe",
        "mahiti",
        "samajla",
        "bar",
        "mi",
        "ani",
        "tar",
    ),
    "hindi": (
        "hai",
        "hain",
        "aap",
        "aapka",
        "aapki",
        "mujhe",
        "bataiye",
        "kijiye",
        "shukriya",
        "kripaya",
        "kaise",
        "kahan",
        "hoga",
        "karenge",
        "aur",
        "mera",
        "meri",
        "nahi",
        "chahiye",
    ),
    "english": (
        "the",
        "your",
        "you",
        "please",
        "thank",
        "thanks",
        "this",
        "that",
        "will",
        "would",
        "hello",
        "good",
        "morning",
        "afternoon",
        "price",
        "offer",
        "today",
        "because",
    ),
}

# Devanagari marker words, checked as substrings because word
# boundaries behave differently around combining characters.
DEVANAGARI_MARKERS: dict[str, tuple[str, ...]] = {
    "marathi": ("आहे", "तुम्ही", "मला", "सांगा", "नको", "धन्यवाद", "काय"),
    "hindi": ("है", "आप", "मुझे", "बताइए", "शुक्रिया", "कैसे", "नहीं"),
}

# Coaching advice keyed by flag type.  Disclosure-specific advice
# lives on each Disclosure definition above.
COACHING_TIPS: dict[str, str] = {
    "negative_language": (
        "Avoid negative or dismissive language; stay polite even "
        "when the customer declines."
    ),
    "late_disclosure": (
        "Give the recording notice and your introduction at the "
        "very start of the call, not partway through."
    ),
    "talk_ratio_imbalance": (
        "Let the customer speak more: ask open questions and pause "
        "instead of talking through the whole call."
    ),
    "long_silence": (
        "Avoid long dead air; narrate what you are doing while the "
        "customer waits, for example while a screen loads."
    ),
    "possible_interruption": (
        "Do not cut the customer off; let them finish their "
        "sentence before replying."
    ),
}
