# VibeFinder System Diagram

Rendered image (kept in sync with the source below): [assets/system_architecture.png](../assets/system_architecture.png) / [assets/system_architecture.svg](../assets/system_architecture.svg).

To regenerate after editing the diagram source (mmdc appends `-1` when extracting from a `.md` file, so rename the result back):

```bash
npx -p @mermaid-js/mermaid-cli mmdc -i diagrams/system_diagram.md -o assets/system_architecture.png -b white -t neutral -w 1800 && mv assets/system_architecture-1.png assets/system_architecture.png
npx -p @mermaid-js/mermaid-cli mmdc -i diagrams/system_diagram.md -o assets/system_architecture.svg -b white -t neutral && mv assets/system_architecture-1.svg assets/system_architecture.svg
```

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

## Notes

- **Input**: a user's stated preferences plus the static song catalog (`data/songs.csv`).
- **Process**: `recommender.py` is the single source of truth for scoring. Guardrails (`validate_user_prefs`) *flag* malformed or self-contradictory profiles but never block scoring — the recommendation is still computed and returned alongside the warning.
- **Output**: the CLI (`main.py`) prints ranked recommendations with score, explanation, and confidence; every run is also written to `recommender.log`.
- **Checking**: two independent layers watch the same core logic —
  - `tests/test_recommender.py` is developer-facing unit testing (pytest), run on every change.
  - `src/evaluate.py` is a standalone reliability harness that exercises realistic and adversarial user profiles end-to-end and reports pass/fail + average confidence.
  - A human is the final checkpoint: reading guardrail warnings, explanations, and test/eval output to judge whether the system's behavior is acceptable, rather than trusting the score alone.
