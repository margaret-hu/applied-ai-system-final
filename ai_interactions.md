# AI Interactions Log

> **Stretch features only.** Only fill in the sections that apply to stretch features you attempted. If you did not attempt a stretch feature, leave its section blank or delete it. This file is not required for the core project.

---

## Agentic Workflow (SF8)

> Document your experience using an AI agent (e.g., Cursor Agent, Claude, Copilot) to make multi-step changes autonomously.

**What task did you give the agent?**

VibeFinder's core (`score_song` / `recommend_songs`) is a fixed linear pipeline: every profile runs through the same steps in the same order, and guardrail warnings are attached but never change what happens next ("flag, don't block" — see [README.md](README.md#design-decisions)). I asked Claude to design and implement a small agentic layer on top of that core — [`src/agent.py`](src/agent.py) — that actually branches: detect when a profile's guardrail warnings signal real ambiguity, try one or more alternate interpretations via discrete tool functions, and use a decision step to pick the best one, with the full reasoning trace captured as structured data instead of only printed to a terminal.

**Prompts used:**

- "Base on the Applied AI System project, do I at least partially satisfy the Agentic Workflow Enhancement stretch feature? If so, what have I satisfied and what is still required?"
- "Agentic Workflow Enhancement — Multi-step reasoning with tool-calls, planning steps, or a decision-making chain is implemented. The agent's intermediate reasoning traces are saved in ai_interactions.md (embedded, or via a committed log file linked from it), not just printed to terminal. — Is the following rubric wording clearer?"
- "Yes, please [sketch a design]."
- "Sure [implement it]."

**What did the agent generate or change?**

- **New file `src/agent.py`**: three tools (`tool_score`, `tool_reweight_trusting_energy`, `tool_fuzzy_match`) plus `plan_and_recommend()`, which validates a profile, scores it, and — only if guardrails flagged a problem — plans and runs the matching repair tool (mood/energy contradiction → drop the conflicting mood and re-score trusting energy; unrecognized genre/mood → fuzzy-match against the real catalog values and re-score) before deciding which interpretation to keep. Also added a `demo()` CLI (`python -m src.agent`) that runs four profiles through the chain and prints the trace.
- **New file `tests/test_agent.py`**: 7 tests covering the one-step path for a clean profile, the branching path for a contradictory profile, a typo that the fuzzy-match tool successfully repairs, an unmatchable genre that correctly declines to guess, and the two tool functions in isolation.
- **Ran `python -m src.agent`**, which appended a trace for four profiles to `recommender.log` (search for logger name `vibefinder.agent` in [recommender.log](recommender.log) — the file also still has the pre-fix runs from before the tiebreaker fix described below, so `chosen=primary` and the later `chosen=fuzzy_matched` for the same reggae profile are both visible side by side). Sample trace for the typo case, printed by the demo:

  ```
  === Typo'd Reggae Fan (fuzzy match should repair both fields) ===
    [1] validate_user_prefs -> 2 warning(s): ["favorite_genre 'reggea' does not match any genre...", "favorite_mood 'happyy' does not match any mood..."]
    [2] tool_score(original profile) -> top='Backroad Letters' confidence=50% score=1.74
    [3] plan: unrecognized genre/mood -> tool_fuzzy_match
        rationale: 'reggea'/'happyy' not in catalog; try closest real catalog value(s)
    [4] tool_score(fuzzy-matched profile) -> top='Island Sidewalks' confidence=50% score=3.46
    [5] decide -> kept 'fuzzy_matched' interpretation (confidence 50%, score 3.46)
        rationale: compared confidence, then raw score on ties, across interpretations (primary=50% (score 1.74), fuzzy_matched=50% (score 3.46))
    Final pick: Island Sidewalks by Coral Roots (confidence 50%)
  ```

**What did you verify or fix manually?**

Running the demo against the project's existing adversarial profiles (Contradictory Chill Rager, Nonexistent Genre Ghost) surfaced a real bug in the first version: the decision step compared candidates by `confidence` alone, and `compute_confidence` (matched signals ÷ 4) is too coarse to tell "the wrong genre, but it happened to score okay on energy/acoustic fit" apart from "the right genre, found via typo repair" — both landed at the same 50% confidence. On the typo'd-reggae test case, that bug meant the agent *found* the correct repaired match (`Island Sidewalks`, a real reggae song) but then discarded it in favor of the literal, wrong-genre interpretation (`Backroad Letters`, a country song) because the tie-break defaulted to the original profile. I added raw score as a secondary tiebreaker (a candidate's total point score, not just how many signal categories fired), re-ran the test, and confirmed the fuzzy-matched interpretation now wins correctly — captured in `test_typo_triggers_fuzzy_match_and_wins_on_score` in `tests/test_agent.py`. This is the same lesson the base recommender's model card already draws about `compute_confidence`: it's cheap and explainable, but coarse enough to hide real differences between candidates, and only adversarial testing (not the two originally-clean demo profiles) exposed it.

---

## Design Pattern (SF10)

> Document how AI helped you choose or implement a design pattern.

**Which design pattern did you use?**

<!-- e.g., Strategy, Factory, Observer, etc. -->

**How did AI help you brainstorm or implement it?**

<!-- Describe the conversation or suggestions that led to your decision -->

**How does the pattern appear in your final code?**

<!-- Point to the relevant class or method -->
