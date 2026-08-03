# 🎧 VibeFinder — Music Recommender Simulation

## Original Project (Modules 1-3)

This project builds on the **Music Recommender Simulation** starter template from Modules 1-3. That starter provided a small [data/songs.csv](data/songs.csv) song catalog and three empty function stubs in [src/recommender.py](src/recommender.py) — `load_songs`, `score_song`, and `recommend_songs` — plus a [src/main.py](src/main.py) runner that expected them to be filled in. Its original goal was narrow on purpose: read tabular song data, compare it against a listener's stated preferences using a simple weighted rule, and return a ranked top-5 with an explanation, as a first exercise in turning raw data into a decision.

Everything past that point — the actual scoring logic, the `Song`/`UserProfile`/`Recommender` object model, the reliability guardrails, confidence scoring, and the test/evaluation suite — is what this project adds on top of that starting point.

---

## Title and Summary

**VibeFinder** is a rule-based music recommender: give it a favorite genre, favorite mood, target energy, and an acoustic-vs-produced preference, and it scores every song in a fixed catalog against that profile, returning a ranked top-5 with a plain-English explanation and a confidence score for each pick.

It matters less for the music and more for what it makes visible: every recommendation a person gets from an app — a playlist, a feed, a search ranking — is the output of some scoring formula, and most of those formulas are invisible. VibeFinder's rules are simple enough to hold in your head, which makes it possible to actually watch how weighting choices produce bias, why "no strong opinion" and "no match" quietly get treated the same way, and why a confident-looking score doesn't mean a trustworthy one. Those are the same failure modes that show up in real recommender and ranking systems, just easier to see here because the whole formula fits in one file.

---

## Architecture Overview

![VibeFinder system architecture](assets/system_architecture.png)

<details>
<summary>Mermaid source</summary>

```mermaid
flowchart TD
    subgraph INPUT["Input"]
        A["User Preferences\ngenre · mood · target_energy · likes_acoustic"]
        DATA[("data/songs.csv\nsong catalog")]
    end

    subgraph PROCESS["Core Recommender (src/recommender.py)"]
        B["validate_user_prefs\nguardrail checks"]
        C["load_songs\nparses & validates catalog rows"]
        D{"score_song\nfor each song"}
        E["compute_confidence\nsignals matched ÷ 4"]
        F["recommend_songs\nsort, take top-K, explain"]
    end

    subgraph OUTPUT["Output"]
        G["CLI Output\nsrc/main.py"]
        LOG[("recommender.log\nINFO + DEBUG + guardrail warnings")]
    end

    subgraph CHECK["Human & Automated Checking"]
        H["Unit Tests\ntests/test_recommender.py\n24 tests: scoring, guardrails, edge cases"]
        I["Evaluation Harness\nsrc/evaluate.py\n8 scenario cases + pass/fail summary"]
        HUMAN(["Human review\nreads warnings, explanations,\nand eval/test output"])
    end

    A --> B
    DATA --> C
    B -- "invalid/contradictory\n→ warning attached, not blocked" --> F
    B -- valid --> F
    C -- "malformed row → skipped + logged" --> C
    C --> D
    D --> E
    E --> F
    F --> G
    F --> LOG

    F -.->|"scored against\nknown-good expectations"| H
    F -.->|"scored against\nrealistic + adversarial profiles"| I
    H --> HUMAN
    I --> HUMAN
    G --> HUMAN
    LOG --> HUMAN
```

</details>

*(Source + notes: [diagrams/system_diagram.md](diagrams/system_diagram.md). Rendered image: [assets/system_architecture.png](assets/system_architecture.png) / [assets/system_architecture.svg](assets/system_architecture.svg).)*

At a glance: a user profile and the CSV catalog both feed into [src/recommender.py](src/recommender.py), which is the single source of truth for scoring. `validate_user_prefs` checks the profile for red flags (unknown genre/mood, out-of-range energy, an internally contradictory mood/energy pairing) but only ever attaches a warning — it never blocks or alters the ranking. `load_songs` does the same job for the catalog side, skipping a malformed row instead of failing the whole load. Every song gets scored against the profile by `score_song`, `compute_confidence` turns the scoring reasons into a 0-100% signal-coverage number, and `recommend_songs` sorts, slices to the top `k`, and returns recommendations plus any warnings. That output reaches a human two ways: directly, through the CLI ([src/main.py](src/main.py)) and `recommender.log`, and indirectly, through two independent checking layers — the pytest suite ([tests/test_recommender.py](tests/test_recommender.py)) and a standalone reliability harness ([src/evaluate.py](src/evaluate.py)) — that both exercise the same core logic and report pass/fail back to a person, rather than the system grading itself.

---

## Setup Instructions

1. Create a virtual environment (optional but recommended):

   ```bash
   python -m venv .venv
   source .venv/bin/activate      # Mac or Linux
   .venv\Scripts\activate         # Windows
   ```

2. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

3. Run the recommender against the 10 sample profiles:

   ```bash
   python -m src.main
   ```

4. Run the reliability harness (8 realistic/adversarial/guardrail cases, pass/fail + confidence summary):

   ```bash
   python -m src.evaluate
   ```

5. Run the test suite:

   ```bash
   pytest
   ```

Every run of `main.py` or `evaluate.py` also appends to `recommender.log` in the project root.

---

## Sample Interactions

**Input** — `{"genre": "pop", "mood": "happy", "energy": 0.8, "likes_acoustic": False}`

```
=== High Energy Pop ===
Top recommendations:
  1. Sunrise City by Neon Echo
     Score: 4.97 | Confidence: 100%
     Reason: Genre (pop) match (+2.00); mood (happy) match (+1.00); energy (0.82 vs 0.80) close match (+1.47); non-acoustic (0.18) fit (+0.50).

  2. Gym Hero by Max Pulse
     Score: 3.80 | Confidence: 75%
     Reason: Genre (pop) match (+2.00); energy (0.93 vs 0.80) close match (+1.30); non-acoustic (0.05) fit (+0.50).
```

**Input** — `{"genre": "lofi", "mood": "chill", "energy": 0.35, "likes_acoustic": True}`

```
=== Chill Lofi ===
Top recommendations:
  1. Library Rain by Paper Lanterns
     Score: 5.00 | Confidence: 100%
     Reason: Genre (lofi) match (+2.00); mood (chill) match (+1.00); energy (0.35 vs 0.35) close match (+1.50); acoustic (0.86) fit (+0.50).

  2. Midnight Coding by LoRoom
     Score: 4.89 | Confidence: 100%
     Reason: Genre (lofi) match (+2.00); mood (chill) match (+1.00); energy (0.42 vs 0.35) close match (+1.40); acoustic (0.71) fit (+0.50).
```

**Input (adversarial)** — `{"genre": "metal", "mood": "chill", "energy": 0.95, "likes_acoustic": True}` — a self-contradictory profile ("chill" mood paired with near-maximum energy):

```
=== Contradictory Chill Rager ===
Guardrail flags (profile still scored below):
  - favorite_mood 'chill' usually implies low energy, but target_energy is 0.95 - this profile may be internally contradictory
Top recommendations:
  1. Iron Rebellion by Black Forge
     Score: 3.50 | Confidence: 50%
     Reason: Genre (metal) match (+2.00); energy (0.95 vs 0.95) close match (+1.50).

  2. Midnight Coding by LoRoom
     Score: 2.21 | Confidence: 50%
     Reason: Mood (chill) match (+1.00); acoustic (0.71) fit (+0.50).
```

That third example is the most important one functionally: it shows the guardrail catching and reporting the contradiction *and* the recommender still returning a full, usable result — flag, don't block. See [model_card.md](model_card.md) for why "Iron Rebellion" — an angry metal track — still lands at #1 despite the user asking for "chill."

---

## Design Decisions

- **Additive point-scoring over anything ML-based.** Every song's score is just genre bonus + mood bonus + energy-closeness + acoustic-fit, summed and sorted. The trade-off is real: it can't learn, generalize, or catch a contradiction on its own. What it buys back is full transparency — for any recommendation, you can point at exactly which rule earned which points — which mattered more for a classroom project meant to expose a recommender's mechanics than one meant to be the best possible recommender.
- **Guardrails that flag, never block.** `validate_user_prefs` can tell you a profile looks malformed or self-contradictory, but `recommend_songs` always still returns a full top-5 regardless. The alternative — refusing to answer a "bad" profile — would make the CLI unpredictable and would hide the exact failure mode (mood losing to genre/energy) that this project exists to demonstrate. The trade-off is that a flagged profile's ranking is exactly as questionable as an unflagged one; only the caller's own judgment, informed by the warning, decides what to do with it.
- **A coarse confidence metric (`matched signals ÷ 4`) over a more nuanced one.** It's cheap to compute and easy to explain, but it can't tell "this category doesn't apply" apart from "this category actively contradicts the request" — both land at the same percentage. Section 10 of [model_card.md](model_card.md) goes deeper on exactly where this breaks.
- **A shared scoring core behind two APIs.** `score_song`/`recommend_songs` (dict-based, functional) and `Recommender` (dataclass-based, OOP) both delegate to the same scoring function rather than duplicating the rule, so the two styles can't drift out of sync with each other.
- **Fail loud on structural problems, fail quiet on row-level ones.** `load_songs` raises immediately if the CSV is missing a required column (there's no safe way to guess the file's shape), but skips and logs an individual malformed row (bad range, duplicate id, empty field) rather than losing the whole catalog over one bad line.

---

## Testing Summary

**What worked:** the 24-test pytest suite ([tests/test_recommender.py](tests/test_recommender.py)) covers parametrized realistic profiles, the three adversarial edge cases, guardrail unit tests, `compute_confidence` and `score_song` unit tests, and `load_songs` data-validation cases (missing column, malformed row, duplicate id) — all passing. The standalone reliability harness ([src/evaluate.py](src/evaluate.py)) currently reports **8/8 cases passing at 80.0% average confidence**, and doubles as a regression check independent of pytest.

**What didn't (at first):** before `validate_user_prefs` existed, an unrecognized genre or mood (e.g. `"vaporwave"`) failed completely silently — no error, no warning, just zeroed-out signals and a quiet fallback to sorting by energy alone. That gap only surfaced by deliberately testing an adversarial profile designed to break the scoring, not from any realistic-profile test. Two temporary experiments (documented in an earlier draft: doubling the energy weight while halving genre's, and disabling the mood check) also showed the ranking reordering exactly as you'd expect once a signal's relative weight changed — confirming the scoring behaves the way its weights say it should, for better and worse.

**What this taught:** realistic-looking test profiles are good at confirming the happy path but bad at finding what actually breaks a system — the three adversarial profiles (a self-contradictory mood/energy pairing, an extreme-but-valid energy value, an unrecognized genre/mood) found real gaps that ten well-behaved profiles never would have. That's also why guardrails and confidence scoring exist at all: they were added *because* testing found a silent failure mode, not planned in from the start.

---

## Reflection

[**Model Card**](model_card.md)

Building this made it obvious that a "smart" recommendation doesn't require anything sophisticated — a handful of additive rules is enough to produce results that mostly feel right, right up until an input hits the edges of what those rules anticipated. The harder lesson was that the system's blind spots weren't bugs to be fixed so much as direct consequences of design choices (which signals get weighted how much, whether "no match" and "no opinion" are the same thing) — and that those blind spots only became visible through deliberately adversarial testing, not through more of the same kind of test. That's a useful way to think about AI systems generally: correctness on expected inputs tells you the mechanism works, but it takes actively trying to break something — with contradictions, extremes, and nonsense — to find out what it actually does under pressure.
