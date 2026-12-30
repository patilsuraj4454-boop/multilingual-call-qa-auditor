# Post-Call Multilingual QA & Compliance Auditor

Audits Marathi / Hindi / English sales and support call transcripts and
produces a coaching scorecard for the agent: which mandatory disclosures
were made (and when), whether any negative language was used, how the
conversation was balanced, and what to improve on the next call.

Standard library only — no packages to install.


## Quickstart

```bash
git clone <repo-url> && cd multilingual-call-qa-auditor
python3 app.py            # dashboard + API on http://localhost:8000
```

No dependencies (Python 3.10+ standard library only). Set `PORT` to change the port.

```bash
curl localhost:8000/api/health
curl localhost:8000/api/sample
curl -X POST localhost:8000/api/audit -H 'Content-Type: application/json' \
  -d '{"transcript": "[00:01] Agent: Namaskar, he call record hot ahe.\n[00:10] Customer: Ho, sanga."}'
# Batch: POST /api/audit/batch  {"transcripts":[{"name":"call-1","transcript":"..."}]}
```

Docker: `docker build -t call-qa-auditor . && docker run -p 8000:8000 call-qa-auditor`

Tests: `python3 -m unittest discover -s tests -v`
## The problem

Call centres and small sales teams in Maharashtra handle calls that mix
Marathi, Hindi and English, often typed in Roman script in call notes.
A QA reviewer listening to every call is slow, and the failures that
matter most are easy to miss in a quick listen:

- The agent never said the call was being recorded.
- Price was quoted but terms, refund policy or consent were skipped.
- The agent talked over the customer, dominated the call, or left long
  stretches of dead air.
- The customer was never given a callback number or any reassurance
  about how their personal information is handled.

This tool reads a timestamped transcript, checks it against a fixed
compliance checklist, and turns the result into a score, a grade and
concrete coaching tips. It is meant for triage and coaching — flagging
the calls a human reviewer should listen to first — not as a
replacement for human judgement.

## Transcript format

One turn per line, with a timestamp and a speaker label:

```text
[00:01] Agent: Namaskar, mi Rahul, ABC Services madhun boltoy. He call quality sathi record hot ahe.
[00:10] Customer: Namaskar, ho sanga, mi aiktoy, plan baddal mala mahiti pahije ahe.
[00:18] Agent: Aaj mi tumhala naveen plan baddal mahiti denyasathi call kela ahe.
```

Rules the parser understands:

- Timestamps are `mm:ss` or `hh:mm:ss`; the square brackets are optional.
- Speaker labels: `Agent` (also `Representative`, `Executive`, `Caller`)
  and `Customer` (also `Graahak` / `Grahak`, `Client`). Labels are
  normalised to `Agent` / `Customer` in the output.
- A line with a speaker label but no timestamp is accepted and stamped
  `00:00`.
- A line that starts no new turn is treated as a continuation of the
  previous turn, which copes with wrapped lines from manual notes.

## Checks

### Mandatory disclosures

Only the agent's turns count as evidence. For every disclosure the
report records whether it was made, plus the timestamp, turn index and
excerpt of the **first** mention, so a reviewer can jump straight to
the evidence.

| Disclosure | Severity if skipped | Expected timing | Example evidence |
|---|---|---|---|
| Identity / company introduction (`identity_intro`) | major | opening 30s | "mi Rahul, ABC Services madhun boltoy", "my name is …", "mera naam …" |
| Recording notice (`recording_notice`) | critical | opening 30s | "call record hot ahe", "recording", "nondani" |
| Purpose of the call (`purpose_of_call`) | minor | opening 30s | "mahiti denyasathi call kela ahe", "calling regarding …" |
| Price disclosed (`price_disclosed`) | major | any time | "kimmat 999 rupaye", "price", "₹", "Rs 499" |
| Terms and refund policy (`terms_disclosed`) | major | any time | "sharti", "refund policy", "paratava", "cancellation" |
| Data-privacy notice (`data_privacy`) | major | any time | "mahiti surakshit rahil", "data privacy", "confidential" |
| Callback number (`callback_number`) | minor | any time | a 10-digit mobile number, "parath call kara", "toll-free" |
| Consent asked (`consent_asked`) | critical | any time | "tumchi parvanagi asel tar … chalel ka?", "sammati", "do you agree" |

A disclosure that is expected early but first appears after 30 seconds
raises a minor `late_disclosure` flag instead of counting as fully
compliant.

### Conduct and conversation checks

| Flag | Severity | How it is detected |
|---|---|---|
| `negative_language` | critical (agent) / minor (customer) | Abusive or dismissive phrases in any turn ("chup", "faltu", "murkh", "shut up", …). One flag per turn, listing the matched phrases. |
| `talk_ratio_imbalance` | major | Agent speaks more than 80% of all words (only judged on calls of at least 15 words). |
| `long_silence` | minor, major over 30s | Estimated dead air over 15s between turns. Speaking time is estimated from word count at 2.5 words/second; silence is the gap left over. |
| `possible_interruption` | major | Agent starts within 2s of a long customer turn (12+ words), or after a customer turn ending in a cut-off marker (`--`, `—`, `...`). |

### Per-turn analysis (reported, not flagged)

- **Sentiment:** positive and negative keyword counts per turn, a net
  score and a `positive` / `negative` / `neutral` label.
- **Language:** a Marathi / Hindi / English guess per turn from
  distinctive marker words, with the hit counts shown so the guess is
  auditable, plus the dominant language of the whole call. A turn with
  no marker word is reported as `unknown`.
- **Metrics:** agent/customer word counts and talk ratio, call
  duration, every inter-turn gap with its estimated silence, the
  longest silence, and every possible interruption (including ones by
  the customer, which are recorded but not held against the agent).

## Scoring model

Every call starts at 100 points. Each flag deducts points by severity,
and polite agent turns earn a small bonus back:

| Severity | Deduction per flag |
|---|---|
| critical | −15 |
| major | −8 |
| minor | −3 |
| Courtesy bonus (polite agent turn) | +1 each, capped at +5 |

The score is clamped to 0–100 and graded **A** (85+), **B** (70+),
**C** (50+) or **D** (below 50). The scorecard includes the full
breakdown — deductions by severity and by flag type, the bonus, and
the final score — plus coaching tips mapped to each flag, so the
number is always explainable. One critical failure (no recording
notice, no consent, abusive language) costs more than several minor
ones, matching how QA scorecards are usually weighted.

## Languages

Patterns cover Roman-script Marathi and Hindi — the way these
languages are commonly typed in chat and call notes — plus English,
and a small set of Devanagari marker words for language detection.
Mixed-language turns are normal in these calls; detection simply picks
the language with the most marker hits in that turn.

## Command line

```bash
# Audit one transcript (JSON output by default)
python3 main.py samples/call.txt
python3 main.py samples/bad_call.txt

# Human-readable scorecard
python3 main.py samples/call.txt --format text

# Batch mode: audit every .txt transcript in a directory
python3 main.py samples/
python3 main.py samples/ --format text
python3 main.py --batch transcripts/ --format json
```

Batch mode reports each file's score, grade and flags, then an
aggregate summary: files audited, average score, grade distribution,
flag counts across the batch, the most-missed disclosures, and the
best and worst calls. That summary is the quickest way to spot a
team-wide coaching theme, such as everyone forgetting the callback
number.

Exit code is `0` on success and `2` when the given path does not exist
(or `--batch` is given a file instead of a directory).

## Library use

```python
from qa import audit, parse

turns = parse("[01:02] Graahak: Ho")   # [{'time': '01:02', 'speaker': 'Customer', 'text': 'Ho'}]
result = audit(open("samples/call.txt").read())
print(result["scorecard"]["score"], result["flags"])
```

`audit()` returns a JSON-serialisable dict with `turns`, `flags`,
`scorecard` (score, grade, turn counts, coaching, breakdown),
`disclosures` (per-disclosure evidence), `metrics`, `sentiment` and
`languages`.

## Sample output

`python3 main.py samples/call.txt --format text`:

```text
============================================================
Call QA Scorecard: call.txt
============================================================
Score: 100/100   Grade: A
Turns: 6 agent / 6 customer   Duration: 90s
Talk ratio: agent 56% / customer 44%   Longest silence: 6s
Dominant language: marathi

Disclosures:
  [OK]      Identity / company introduction (first at 00:01)
  [OK]      Recording notice (first at 00:01)
  [OK]      Purpose of the call (first at 00:18)
  [OK]      Price disclosed (first at 00:34)
  [OK]      Terms and refund policy (first at 00:34)
  [OK]      Data-privacy notice (first at 00:50)
  [OK]      Callback number (first at 01:08)
  [OK]      Consent asked (first at 01:24)

Flags: none

Scoring breakdown:
  Starting score:    100
  Courtesy bonus:    +2
  Final score:       100

Coaching: none needed, keep it up.
```

The contrasting `samples/bad_call.txt` skips seven disclosures and
uses negative language, scoring 25/100 (grade D) with a coaching tip
for every failure. `python3 main.py samples/ --format text` audits
both together and summarises the batch.

## Dashboard

Open `dashboard.html` in any browser — it is a single self-contained
file (inline CSS/JS, no CDN, no network) and works fully offline.
It presents the two bundled samples side by side as an interactive
QA scorecard in a call-centre purple/teal theme:

- **Call selector** — switch between the compliant sample
  (`samples/call.txt`, 100/100, grade A) and the failing sample
  (`samples/bad_call.txt`, 25/100, grade D); every panel updates.
- **Agent scorecard** — animated score gauge with grade and verdict,
  plus breakdown bars (compliance, courtesy, talk balance, customer
  sentiment, opening) and the severity-weighted points arithmetic.
- **Disclosure checklist** — all 8 mandatory disclosures with
  done / late / missed status, severity if skipped, and the
  timestamp of the first mention; clicking a row jumps to the
  evidence turn in the transcript (or reports it was never said).
- **Talk-ratio chart** — donut and stacked bar for agent vs customer
  word share against the 80% imbalance limit, plus a words-per-turn
  bar chart; clicking a bar opens that turn.
- **Transcript timeline** — every turn with timestamp, detected
  language (Marathi / Hindi / English) and sentiment, filterable by
  All / Agent / Customer / Flagged only; clicking a turn expands the
  reviewer note explaining its flags or disclosure evidence.
- **Coaching tips** — prioritised, call-specific advice, with a
  button to copy a plain-text scorecard summary for sharing with
  the agent or a supervisor.

The dashboard is a presentation layer over the same scoring model
described above; the CLI remains the source of truth for auditing
new transcripts.

## Architecture

```text
main.py                 CLI entry point (thin wrapper)
qa.py                   Backwards-compatible re-exports (audit, parse, …)
call_qa/
  __init__.py           audit() — assembles checks + scorecard
  lexicon.py            Disclosure definitions, word lists, coaching tips
  parser.py             Transcript parsing, speaker aliases, timestamps
  checks.py             Disclosure evidence, negative language, talk
                        ratio / silence / interruption heuristics,
                        per-turn sentiment and language detection
  scoring.py            Severity-weighted score, grades, coaching mapping
  report.py             Text scorecard, batch aggregation and rendering
  cli.py                Argument parsing, single-file and batch modes
dashboard.html          Offline interactive scorecard (good vs bad sample)
samples/                call.txt (compliant) and bad_call.txt (failing)
tests/test_qa.py        Unit and CLI tests
```

All language-specific vocabulary lives in `lexicon.py`, so extending
coverage — a new disclosure, more phrases, another language's marker
words — does not require touching the checking logic. Thresholds
(opening window, silence limits, talk-ratio limit, speaking pace) are
named constants at the top of `checks.py`, and severity weights are in
`scoring.py`.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

The suite covers the sample calls, parser aliases and continuation
lines, disclosure evidence and late-disclosure timing, the timing
heuristics, language and sentiment detection, scoring arithmetic,
batch aggregation, text reports, and the CLI in JSON, text and batch
modes.

## Limitations

- **Keyword matching, not understanding.** A disclosure counts when a
  known phrase appears in an agent turn. Unusual phrasing will be
  missed, and a phrase used in the wrong sense (for example quoting
  the customer) can count as evidence. Treat flags as review prompts.
- **Roman-script bias.** Marathi/Hindi coverage is strongest in Roman
  script; Devanagari support is limited to a few language markers.
- **Timing is estimated.** Transcripts record turn start times only,
  so silence and interruption detection infer speaking time from word
  count. Overlapping speech, hold music and transfers are invisible.
- **Sentiment and language are heuristics.** Marker-word counting
  cannot read sarcasm, negation scope or code-switching nuance.
- **No audio.** The tool audits transcripts; producing the transcript
  (recording, transcription, speaker separation) is out of scope.

## Roadmap

- Configurable disclosure sets and severity weights per campaign
  (for example, stricter consent rules for financial products).
- CSV export of batch results for spreadsheet review, and a
  per-agent roll-up across a directory of calls.
- Wider Devanagari phrase coverage and spelling-variant tolerance
  (for example `kimmat` / `kimat` / `keemat`).
- Negation handling so "refund nahi milel" is not read as a refund
  disclosure, and customer-sentiment trend across the call.
- Optional thresholds file so QA leads can tune silence and
  talk-ratio limits without editing code.

## Local ML

Standard-library models trained in-process on bundled examples — no
API key or extra packages needed:

- **Multinomial Naive Bayes** sentiment (positive / neutral /
  negative) and language identification (English / Hindi / Marathi,
  Roman and Devanagari).
- **Ridge regression** predicts the QA score from disclosure
  coverage, talk ratio, sentiment shares, silence and flag load;
  the predicted-vs-actual gap flags unusual scoring.

Every audit result includes an `ml` section with per-turn labels;
`POST /api/ml/classify` with `{"text": ...}` classifies one utterance.


## Production readiness

Live-wired MVP: `python3 app.py` serves the dashboard, `/health`, and JSON APIs; Docker and CI are included. Enterprise production still requires external setup: No telephony, recording, speech-to-text, diarization, CRM or SSO integration. Add authentication, a managed database, secrets management, observability and backups before handling real customer data.
