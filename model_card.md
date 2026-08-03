# 🎧 Model Card: Music Recommender Simulation

## 1. Model Name  

**VibeFinder 1.0** — a rule-based recommender that scores songs against a listener's stated genre, mood, energy, and acoustic preferences.

---

## 2. Intended Use  

VibeFinder takes a listener's stated taste — favorite genre, favorite mood, target energy, and an acoustic-vs-produced preference — and scores every song in a fixed catalog against it, returning a ranked top-5 with a plain-English explanation for each pick. It assumes the genre and mood will exactly match a tag already in the catalog, that the stated preferences are internally consistent, and that one snapshot of taste is enough — there's no fuzzy matching, contradiction-checking, or history/feedback loop. This is a classroom project for making a recommender's mechanics and biases easy to see, not a production system: the catalog is a tiny, hardcoded 18 songs, with no real user data, accounts, or persistence.

---

## 3. How the Model Works  

Think of it as a point system. Each song has a genre tag, a mood tag, and a few numbers (energy, tempo, valence, danceability, acousticness); each listener profile states a favorite genre, favorite mood, target energy, and acoustic-vs-produced preference. Scoring a song hands out points piece by piece:

- **Genre match** — a big chunk of points if the genre matches exactly
- **Mood match** — a smaller chunk if the mood matches exactly
- **Energy fit** — a sliding amount based on closeness to the target energy (perfect match scores highest, tapering off with distance)
- **Acoustic fit** — a small flat bonus if the song's acousticness lines up with the stated preference

The four pieces sum into one score, the catalog sorts highest-to-lowest, and the top five come back with a sentence explaining which pieces earned points. The starter project only had empty stubs for loading and scoring — I filled in all of that logic plus the explanation sentences, added a dataclass-based `Song`/`UserProfile`/`Recommender` API so a functional and an OOP style share the same rules, and made sure output shows the artist's name next to the title.

Since then I added a second layer on top of the same scoring, without changing it: `validate_user_prefs` flags a profile with an unrecognized genre/mood, an out-of-range energy value, or a mood that contradicts the requested energy (e.g. "chill" with `target_energy=0.95`) — as a warning string, never a block. `compute_confidence` reports what fraction of the four signal categories actually earned points for a pick, so a caller can see how much of their stated taste was used, not just the raw score. Both APIs expose this the same way, `load_songs` now skips a malformed row instead of crashing the whole load, and every run logs to `recommender.log`.

---

## 4. Data  

The catalog (`data/songs.csv`) has 18 songs, unmodified from the starter project:

- **15 genres**: pop, lofi, rock, ambient, jazz, synthwave, indie pop, hip-hop, country, classical, metal, reggae, folk, salsa, EDM
- **14 moods**: happy, chill, intense, moody, relaxed, focused, confident, nostalgic, melancholic, angry, playful, sad, romantic, euphoric

Most genres and nearly all moods appear on only one or two songs. That gives every test profile a clean "signature song," but leaves almost no overlap to test finer-grained taste — there's no way to compare two pop songs with different moods, since pop's two entries don't share one.

**Missing from the data entirely:** lyrics/language, sub-genre or fusion tags (a song is exactly one genre), vocal-vs-instrumental distinction, cultural/regional context, era/decade, and any listening-history or collaborative signal. The model only ever knows these nine CSV columns.

---

## 5. Strengths  

VibeFinder performs best when a few conditions line up:

- **Genre is near-unique in the catalog** — Melancholic Classical, Sad Acoustic Folk, Nostalgic Country, Playful Reggae, and Romantic Salsa all land a confident, obviously-correct #1 pick (score at/near the 5.00 max), because there's essentially one "signature song" per genre and every signal points at the same track.
- **Energy ordering never misbehaves** — closer energy always scores higher than farther energy, with no reversals within a profile.
- **The acoustic bonus tracks a real split, not an arbitrary line** — electronic/pop/EDM tracks sit under 0.20 acousticness while folk/classical/ambient sit above 0.85, so "likes acoustic" vs. "likes produced" cleanly separates two genuine clusters.

High Energy Pop and Chill Lofi are the clearest overall wins: pick, score, and explanation all read as obviously correct, with no need to second-guess the reasoning.

---

## 6. Limitations and Bias 

The "Contradictory Chill Rager" test (`genre=metal`, `mood=chill`, `target_energy=0.95`) exposed the core weakness: the #1 pick was "Iron Rebellion," an angry metal track — the exact opposite of the requested mood. Genre match (+2.00) and energy closeness (+1.50) sum independently of mood, so a song can rack up enough points from those two alone to outrank anything that actually matches the stated mood. The scoring has no concept of internal contradiction or overall coherence — it just adds independent points — so it overfits to whichever single feature carries the most weight (genre, then energy). A fairer design would weigh mood mismatches more heavily when genre and energy already dominate, or flag when a song's defining descriptor directly conflicts with what the user asked for.

---

## 7. Evaluation  

I originally ran 13 profiles against the full catalog:

- **10 "realistic" taste profiles** — High Energy Pop, Deep Intense Rock, Chill Lofi, Romantic Salsa, Melancholic Classical, Angry Metal, Nostalgic Country, Euphoric EDM, Playful Reggae, Sad Acoustic Folk
- **3 adversarial edge cases designed to break the scoring** — Contradictory Chill Rager, Extreme Zero Energy Euphoria, Nonexistent Genre Ghost

For each one I checked two things:

1. Did the #1 pick actually match the genre and mood the profile asked for?
2. Did the runner-ups (ranks 2-5) make sense, or were they just "loud coincidences" — songs that scored well for reasons that had nothing to do with what the user said they wanted?

`src/main.py` now only runs the 10 realistic profiles — the 3 adversarial ones moved out to `tests/test_recommender.py` (parametrized + dedicated adversarial tests) and to a standalone reliability harness, `src/evaluate.py`, which re-runs a mix of realistic, adversarial, and guardrail checks end-to-end and prints a pass/fail summary. The current run is 8/8 passing, with an average confidence of 80.0% across the cases that produce a score.

What surprised me is how often the runner-up slots are filled by the same handful of high-energy songs (`Gym Hero`, `Storm Runner`, `Iron Rebellion`, `Starlight Surge`) regardless of genre or mood, purely because they all sit in the 0.84-0.95 energy band — the model isn't really recommending five different things, it's recommending one good match plus four "close enough on energy" filler songs. It was also surprising, and a little concerning, that when a genre or mood string doesn't exist in the catalog at all (like `vaporwave` or `ecstatic`), the system used to fail silently — no error, no warning, just zeroed-out signals and a quiet fallback to sorting by energy alone. That gap is exactly what led me to add `validate_user_prefs`: it now flags an unrecognized genre/mood, an out-of-range energy value, or an energy target that contradicts the stated mood, and reports the warning alongside the recommendations. The ranking itself doesn't change — a flagged profile is still scored and returned the same way — but the caller is no longer left to guess that part of their profile went unused.

**Pairwise comparisons:**

- **High Energy Pop vs. Deep Intense Rock** — these ask for similar energy (0.80 vs 0.90) but a different genre and mood, and the #1 picks are correctly different (`Sunrise City`, pop/happy vs `Storm Runner`, rock/intense). But `Gym Hero` (genre pop, mood *intense*, energy 0.93) lands as the #2 pick in **both** lists — for the pop fan it only really matches on genre + energy (its mood is "intense," not "happy"), and for the rock fan it only matches on mood + energy (its genre is "pop," not "rock"). This is exactly the "why does Gym Hero keep showing up for Happy Pop" question: the model doesn't require all three categorical/numeric signals to line up, it just adds partial credit from whichever two happen to agree, so a song that's a clean miss on one whole dimension can still out-rank songs that only nail a single dimension.
- **High Energy Pop vs. Chill Lofi** — opposite ends of the energy dial (0.80 vs 0.35). Here the system behaves exactly as expected: zero overlap between the two top-5 lists, which makes sense — energy is doing real, sensible discriminating work when it isn't competing with a genre/mood mismatch.
- **Melancholic Classical vs. Sad Acoustic Folk** — different genre and mood, but nearly identical energy target (0.30) and both prefer acoustic songs. Three of the five recommended songs are literally the same (`Spacewalk Thoughts`, `Library Rain`, `Coffee Shop Stories`) in both lists. This makes sense once you notice that after the #1 exact-match song is chosen, every remaining song is basically being sorted by "how low-energy and acoustic is it" — genre and mood stop mattering because none of the leftover songs match either profile's genre/mood anyway.
- **Euphoric EDM vs. Angry Metal** — both ask for very high energy (0.90 and 0.95) with completely different genre/mood. Four of the same songs (`Storm Runner`, `Gym Hero`, `Iron Rebellion`, `Midnight Roses`) show up as filler in both lists, in nearly the same order. In plain terms: ask for "loud," in any genre, and you'll get roughly the same stack of loud songs — the model has a much better sense of "high energy" than it does of "this specific vibe."
- **Contradictory Chill Rager vs. Angry Metal** — same genre (metal) and almost the same energy target (0.95), but one profile pairs that with mood "chill" and the other with mood "angry." Angry Metal correctly scores `Iron Rebellion` a perfect 5.00 because all four signals line up. Contradictory Chill Rager *also* puts `Iron Rebellion` in the #1 slot (score 3.50) on genre + energy alone — even though the user explicitly asked for "chill" — while the songs that actually match "chill" (`Midnight Coding`, `Library Rain`, `Spacewalk Thoughts`) get outscored and pushed to ranks 2-4. This is the clearest proof that mood is treated as a bonus on top of the score, not a real constraint the system checks against.
- **Extreme Zero Energy Euphoria vs. Nonexistent Genre Ghost** — both are edge cases, but instructively different: "ambient" is a real genre in the catalog, so `Spacewalk Thoughts` still gets its +2.00 genre bonus and wins #1. "Vaporwave" (and mood "ecstatic") don't exist anywhere in the catalog, so genre and mood contribute nothing for every song, and the entire top 5 collapses into "the five highest-energy songs in the whole catalog," full stop. Comparing the two shows exactly where the fallback behavior kicks in: one unmatched category (genre) still leaves mood or energy to do useful work, but two unmatched categories at once leaves energy as the *only* signal, and the recommender can't tell the difference between "no strong opinion" and "profile made up of nonsense values."

### Terminal Output: Adversarial Edge-Case Profiles (current behavior, with guardrails + confidence)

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

  3. Library Rain by Paper Lanterns
     Score: 2.10 | Confidence: 50%
     Reason: Mood (chill) match (+1.00); acoustic (0.86) fit (+0.50).

  4. Spacewalk Thoughts by Orbit Bloom
     Score: 2.00 | Confidence: 50%
     Reason: Mood (chill) match (+1.00); acoustic (0.92) fit (+0.50).

  5. Starlight Surge by Aurora Pulse
     Score: 1.48 | Confidence: 25%
     Reason: Energy (0.94 vs 0.95) close match (+1.48).
```

```
=== Extreme Zero Energy Euphoria ===
Guardrail flags (profile still scored below):
  - favorite_mood 'euphoric' usually implies high energy, but target_energy is 0.0 - this profile may be internally contradictory
Top recommendations:
  1. Spacewalk Thoughts by Orbit Bloom
     Score: 3.08 | Confidence: 50%
     Reason: Genre (ambient) match (+2.00); energy (0.28 vs 0.00) reasonable match (+1.08).

  2. Starlight Surge by Aurora Pulse
     Score: 1.59 | Confidence: 50%
     Reason: Mood (euphoric) match (+1.00); non-acoustic (0.04) fit (+0.50).

  3. Clair de Lune by Claude Debussy
     Score: 1.05 | Confidence: 25%
     Reason: Energy (0.30 vs 0.00) reasonable match (+1.05).

  4. Autumn Window by Maple & Hollow
     Score: 1.02 | Confidence: 25%
     Reason: Energy (0.32 vs 0.00) reasonable match (+1.02).

  5. Library Rain by Paper Lanterns
     Score: 0.98 | Confidence: 25%
     Reason: Energy (0.35 vs 0.00) reasonable match (+0.98).
```

```
=== Nonexistent Genre Ghost ===
Guardrail flags (profile still scored below):
  - favorite_genre 'vaporwave' does not match any genre in the catalog; genre points will always be 0 for this profile
  - favorite_mood 'ecstatic' does not match any mood in the catalog; mood points will always be 0 for this profile
Top recommendations:
  1. Iron Rebellion by Black Forge
     Score: 1.42 | Confidence: 25%
     Reason: Energy (0.95 vs 1.00) close match (+1.42).

  2. Starlight Surge by Aurora Pulse
     Score: 1.41 | Confidence: 25%
     Reason: Energy (0.94 vs 1.00) close match (+1.41).

  3. Gym Hero by Max Pulse
     Score: 1.40 | Confidence: 25%
     Reason: Energy (0.93 vs 1.00) close match (+1.40).

  4. Storm Runner by Voltline
     Score: 1.36 | Confidence: 25%
     Reason: Energy (0.91 vs 1.00) close match (+1.36).

  5. Midnight Roses by Sol del Barrio
     Score: 1.26 | Confidence: 25%
     Reason: Energy (0.84 vs 1.00) reasonable match (+1.26).
```

### Reliability Harness (`src/evaluate.py`)

Beyond the pairwise comparisons above, `src/evaluate.py` runs 8 predefined cases end-to-end — 3 realistic top-pick checks, 1 extreme-value edge case, 2 guardrail-flag checks, 1 guardrails-never-block check, and 1 malformed-CSV-row check — and logs every run to `recommender.log`. Current result: **8/8 passed, 80.0% average confidence** across the cases that produce a score.

| # | Case | Result | Top pick / detail | Confidence |
|---|------|:------:|--------------------|:----------:|
| 1 | Realistic: High Energy Pop | PASS | `Sunrise City` (pop/happy), score 4.97 | 100% |
| 2 | Realistic: Chill Lofi | PASS | `Library Rain` (lofi/chill), score 5.00 | 100% |
| 3 | Realistic: Sad Acoustic Folk | PASS | `Autumn Window` (folk/sad), score 4.97 | 100% |
| 4 | Edge case: Extreme Zero Energy Euphoria | PASS | `Spacewalk Thoughts` (ambient/chill), score 3.08 — genre still wins on a real value | 50% |
| 5 | Guardrail: Contradictory Chill Rager flags contradiction | PASS | warns: mood "chill" implies low energy, but `target_energy=0.95` | — |
| 6 | Guardrail: Nonexistent Genre Ghost flags unknown genre | PASS | warns: genre "vaporwave" and mood "ecstatic" both unmatched | — |
| 7 | Guardrail: flags do not block recommendations | PASS | 5 recommendations returned despite 1 warning | — |
| 8 | Data validation: malformed CSV row is skipped, not fatal | PASS | loaded 1/2 rows (1 good, 1 out-of-range) | — |

<details>
<summary>Raw <code>python -m src.evaluate</code> output</summary>

```
=== VibeFinder Reliability Evaluation ===

[PASS] Realistic: High Energy Pop
       top pick='Sunrise City' (pop/happy) score=4.97 confidence=100%
[PASS] Realistic: Chill Lofi
       top pick='Library Rain' (lofi/chill) score=5.00 confidence=100%
[PASS] Realistic: Sad Acoustic Folk
       top pick='Autumn Window' (folk/sad) score=4.97 confidence=100%
[PASS] Edge case: Extreme Zero Energy Euphoria (genre still wins on a real value)
       top pick='Spacewalk Thoughts' (ambient/chill) score=3.08 confidence=50%
[PASS] Guardrail: Contradictory Chill Rager flags contradiction
       warnings=["favorite_mood 'chill' usually implies low energy, but target_energy is 0.95 - this profile may be internally contradictory"]
[PASS] Guardrail: Nonexistent Genre Ghost flags unknown genre
       warnings=["favorite_genre 'vaporwave' does not match any genre in the catalog; genre points will always be 0 for this profile", "favorite_mood 'ecstatic' does not match any mood in the catalog; mood points will always be 0 for this profile"]
[PASS] Guardrail: flags do not block recommendations
       5 recommendation(s) returned despite 1 warning(s)
[PASS] Data validation: malformed CSV row is skipped, not fatal
       loaded 1 song(s) from a 2-row file (1 good, 1 malformed)

8/8 cases passed. Average confidence (scored cases): 80.0%
```

</details>

---

## 8. Future Work  

- **Use the unused features** — `valence`, `danceability`, and `tempo_bpm` are loaded but never scored; add them as optional preferences ("something danceable," a tempo range).
- **Soften genre matching** — replace exact-string matching with genre adjacency (so "pop" and "indie pop" count as close, not a total miss), and let a user name a secondary/backup genre or mood.
- **Explain the misses, not just the hits** — an explanation currently only lists what earned points, so a user can't tell their mood was ignored (as in "Contradictory Chill Rager") without reading the score breakdown.
- **Add diversity** — cap how many songs from one artist can appear in a top-5, and swap in an occasional wildcard pick outside the stated genre.
- **Let users weight the signals** — some people care far more about energy than genre — and add a contradiction check that flags profiles like "chill" + "metal" instead of silently scoring them.

---

## 9. Personal Reflection  

Building this made it clear that a recommender doesn't need anything fancy to feel "smart" — a handful of additive rules is enough to produce results that mostly feel right. But that same simplicity hides real problems: whichever signal carries the biggest number quietly runs the show, and only adversarial testing (contradictory prefs, extreme values, made-up genres) revealed that mood is basically a tie-breaker and an unrecognized genre silently degrades the system to "sort by energy." The most unexpected finding was that the bias isn't about which genres the system "likes" — it's structural, baked into the relative weights, and would show up no matter which genres or moods filled the catalog. That reframes how I think about real recommenders: a feed that feels repetitive or fixated probably isn't malicious or badly sourced — it's more likely that one or two easy-to-measure signals (like recency or engagement) are quietly outweighing everything else in a formula nobody outside the team ever sees.

---

## 10. Addendum: Guardrails, Misuse, and AI Collaboration

*Sections 3, 6, and 7 above now describe the reliability guardrails (`validate_user_prefs`, `compute_confidence`) directly. This addendum covers the two questions those sections don't: misuse potential, and AI collaboration.*

### 10.1 One Limitation Worth Restating

The guardrails only *flag* the problems in Section 6, they don't fix them — and `compute_confidence` (`len(reasons) / 4`, [src/recommender.py:73-75](src/recommender.py#L73-L75)) can't distinguish "mismatch" from "doesn't apply." "Contradictory Chill Rager" (mood actively contradicts the request) and "Extreme Zero Energy Euphoria" (mood/acoustic simply don't apply to an edge-case profile) both land at exactly 50% confidence on their top pick ([tests/test_recommender.py:141](tests/test_recommender.py#L141), [tests/test_recommender.py:155](tests/test_recommender.py#L155)) — one is a much worse sign than the other, and the metric treats them identically.

### 10.2 Could This AI Be Misused?

- **Deceptive confidence / false authority.** The output always looks clean and considered — a two-decimal score plus a full explanatory sentence — even when the match is weak or the profile was self-contradictory. `confidence` and `warnings` exist specifically to counter this ([src/recommender.py:250-276](src/recommender.py#L250-L276)), but nothing forces a caller to actually display them. A UI built on top of this could show a manipulated or low-signal placement with the same visual authority as a strong match. **Prevention:** always render `confidence` and `warnings` next to the score, and soften or suppress picks below a confidence floor instead of presenting them uniformly.
- **Gaming a public, deterministic scoring formula.** The exact weights and thresholds (genre +2.00, mood +1.00, energy up to +1.50, acoustic bonus at 0.6/0.4 — [src/recommender.py:15-20](src/recommender.py#L15-L20)) are simple and fully visible in source, and nothing cross-checks a catalog row's tags against the actual audio. A metadata submitter could hand-tune `genre`/`mood`/`energy`/`acousticness` purely to maximize placement rather than describe the song honestly. **Prevention:** don't expose the exact weight constants to whoever supplies catalog metadata in a real deployment, and validate self-reported tags against an independent signal before trusting them.
- **Unescaped text passthrough.** Catalog and profile strings flow directly into f-string explanations ([src/recommender.py:211-248](src/recommender.py#L211-L248)) and into `recommender.log` ([src/recommender.py:250-276](src/recommender.py#L250-L276)) with no sanitization. Fine for a terminal/log file; if this logic were ever wired into a web UI that renders `explanation` as HTML, those same strings would need escaping to avoid a stored-XSS path through a catalog row or a free-text profile field. **Prevention:** treat this module's output as plain text only, and escape at whatever boundary eventually renders it.

### 10.3 What Surprised Me About Reliability (One More)

Beyond what Section 7 already covers, the sharpest surprise was that no guardrail case ever refuses to answer — it never does. Every flagged profile, no matter how malformed or contradictory, still returns a full ranked top-5 ([src/evaluate.py:71-83](src/evaluate.py#L71-L83)); the guardrails only ever add a warning, never a refusal.

### 10.4 Collaboration with AI During This Project

**A helpful suggestion:** the guardrail contract of "flag, don't block." `validate_user_prefs` ([src/recommender.py:78-116](src/recommender.py#L78-L116)) surfaces warnings about malformed or self-contradictory profiles, but `recommend_songs` never uses those warnings to withhold or alter the ranking — it always still returns a full top-5, with warnings attached alongside. The contract is deliberate enough to have its own dedicated tests (`test_contradictory_chill_rager_flagged_but_still_ranks`, `test_nonexistent_genre_ghost_flags_both_unknown_signals`) and its own evaluation case (`case_guardrails_do_not_block` in [src/evaluate.py:71-83](src/evaluate.py#L71-L83)). It's a good call: the CLI stays predictable and never just refuses to answer, while still giving a caller enough information to judge the result's trustworthiness themselves.

**A flawed suggestion:** the `compute_confidence` heuristic itself. Measuring confidence as "how many of the 4 categories fired, out of 4" treats every fired category as equally trustworthy and every non-fired category as equally neutral. As shown above, that's exactly where it breaks: a mood that actively *contradicts* the request and a mood that simply *doesn't apply* both register as "one missing category" and land on the same 50%, even though one of those is a much worse sign for whether the recommendation is actually right. A more honest metric would need to separate "this category had nothing to say" from "this category actively disagreed."
