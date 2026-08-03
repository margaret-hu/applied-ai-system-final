"""
Lightweight agentic layer on top of the deterministic recommender core.

recommend_songs() in recommender.py always runs the same fixed steps for
every profile - guardrails flag problems but never change what happens next.
plan_and_recommend() below branches: a clean profile takes a one-step path,
while a profile with a guardrail warning triggers alternate-interpretation
tools, and a confidence comparison decides which interpretation to keep.

Usage:
    python -m src.agent
"""

import difflib
import logging
from typing import Dict, List, Optional

try:
    from .recommender import load_songs, recommend_songs, validate_user_prefs
except ImportError:
    from recommender import load_songs, recommend_songs, validate_user_prefs

logger = logging.getLogger("vibefinder.agent")

FUZZY_MATCH_CUTOFF = 0.6


def tool_score(profile: Dict, songs: List[Dict]) -> Dict:
    """Tool: run the deterministic scoring core and surface the top pick's confidence and raw score."""
    result = recommend_songs(profile, songs, k=5)
    recs = result["recommendations"]
    top_confidence = recs[0][3] if recs else 0.0
    top_score = recs[0][1] if recs else 0.0
    return {"profile": profile, "result": result, "confidence": top_confidence, "top_score": top_score}


def tool_reweight_trusting_energy(profile: Dict) -> Dict:
    """Tool: repair a mood/energy contradiction by dropping the conflicting mood,
    so scoring trusts the numeric energy target instead of the qualitative mood label."""
    repaired = dict(profile)
    repaired["mood"] = ""
    return repaired


def tool_fuzzy_match(profile: Dict, songs: List[Dict]) -> Optional[Dict]:
    """Tool: repair an unrecognized genre/mood by matching it to the closest real
    catalog value. Returns None if nothing is close enough to be a plausible fix."""
    catalog_genres = sorted({s["genre"] for s in songs})
    catalog_moods = sorted({s["mood"] for s in songs})
    repaired = dict(profile)
    changed = False

    genre = str(profile.get("genre", ""))
    genre_matches = difflib.get_close_matches(genre, catalog_genres, n=1, cutoff=FUZZY_MATCH_CUTOFF)
    if genre_matches and genre_matches[0].lower() != genre.lower():
        repaired["genre"] = genre_matches[0]
        changed = True

    mood = str(profile.get("mood", ""))
    mood_matches = difflib.get_close_matches(mood, catalog_moods, n=1, cutoff=FUZZY_MATCH_CUTOFF)
    if mood_matches and mood_matches[0].lower() != mood.lower():
        repaired["mood"] = mood_matches[0]
        changed = True

    return repaired if changed else None


def _describe(candidate: Dict) -> str:
    recs = candidate["result"]["recommendations"]
    if not recs:
        return "no songs scored"
    top_song = recs[0][0]
    return f"top={top_song['title']!r} confidence={candidate['confidence']:.0f}% score={candidate['top_score']:.2f}"


def plan_and_recommend(profile: Dict, songs: List[Dict]) -> Dict:
    """Runs the primary scoring, and if guardrails flag ambiguity, plans and tries
    alternate interpretations, picking whichever produces the highest-confidence
    top pick. Returns the winning result plus a step-by-step reasoning trace."""
    trace: List[Dict] = []

    warnings = validate_user_prefs(profile, songs)
    trace.append({
        "step": len(trace) + 1,
        "action": "validate_user_prefs",
        "result": f"{len(warnings)} warning(s): {warnings}" if warnings else "no warnings",
    })

    primary = tool_score(profile, songs)
    trace.append({
        "step": len(trace) + 1,
        "action": "tool_score(original profile)",
        "result": _describe(primary),
    })

    if not warnings:
        trace.append({
            "step": len(trace) + 1,
            "action": "decide",
            "result": "accepted primary scoring",
            "rationale": "no guardrail warnings - no ambiguity to resolve",
        })
        return {**primary["result"], "profile": profile, "confidence": primary["confidence"], "trace": trace}

    candidates = [("primary", primary)]

    if any("internally contradictory" in w for w in warnings):
        alt_profile = tool_reweight_trusting_energy(profile)
        alt = tool_score(alt_profile, songs)
        trace.append({
            "step": len(trace) + 1,
            "action": "plan: contradiction detected -> tool_reweight_trusting_energy",
            "rationale": "mood and target_energy disagree; try trusting the numeric energy target over the mood label",
        })
        trace.append({
            "step": len(trace) + 1,
            "action": "tool_score(reweighted profile)",
            "result": _describe(alt),
        })
        candidates.append(("reweighted", alt))

    if any("does not match any" in w for w in warnings):
        fuzzy_profile = tool_fuzzy_match(profile, songs)
        trace.append({
            "step": len(trace) + 1,
            "action": "plan: unrecognized genre/mood -> tool_fuzzy_match",
            "rationale": f"'{profile.get('genre')}'/'{profile.get('mood')}' not in catalog; try closest real catalog value(s)",
        })
        if fuzzy_profile is not None:
            alt = tool_score(fuzzy_profile, songs)
            trace.append({
                "step": len(trace) + 1,
                "action": "tool_score(fuzzy-matched profile)",
                "result": _describe(alt),
            })
            candidates.append(("fuzzy_matched", alt))
        else:
            trace.append({
                "step": len(trace) + 1,
                "action": "tool_score(fuzzy-matched profile)",
                "result": "skipped - no sufficiently close catalog value found",
            })

    # Confidence alone isn't a fine enough tiebreaker: a wrong-genre guess that
    # scores decently on energy/acoustic fit can land on the same confidence
    # (matched-signal count) as a typo-repaired profile that found the *right*
    # genre. Raw score breaks that tie because it reflects how strong the match
    # actually is, not just how many signal categories fired.
    winner_label, winner = max(candidates, key=lambda pair: (pair[1]["confidence"], pair[1]["top_score"]))

    summary = ", ".join(
        f"{label}={cand['confidence']:.0f}% (score {cand['top_score']:.2f})" for label, cand in candidates
    )
    trace.append({
        "step": len(trace) + 1,
        "action": "decide",
        "result": f"kept '{winner_label}' interpretation (confidence {winner['confidence']:.0f}%, score {winner['top_score']:.2f})",
        "rationale": f"compared confidence, then raw score on ties, across interpretations ({summary})",
    })

    logger.info(
        "plan_and_recommend profile=%s -> chosen=%s confidence=%.0f%% steps=%d",
        profile, winner_label, winner["confidence"], len(trace),
    )

    return {**winner["result"], "profile": winner["profile"], "confidence": winner["confidence"], "trace": trace}


def _print_trace(name: str, profile: Dict, songs: List[Dict]) -> None:
    print(f"\n=== {name} ===")
    outcome = plan_and_recommend(profile, songs)
    for step in outcome["trace"]:
        line = f"  [{step['step']}] {step['action']}"
        if "result" in step:
            line += f" -> {step['result']}"
        print(line)
        if "rationale" in step:
            print(f"      rationale: {step['rationale']}")
    top_song = outcome["recommendations"][0][0] if outcome["recommendations"] else None
    if top_song:
        print(f"  Final pick: {top_song['title']} by {top_song['artist']} (confidence {outcome['confidence']:.0f}%)")


def demo() -> None:
    songs = load_songs("data/songs.csv")
    _print_trace(
        "Contradictory Chill Rager",
        {"genre": "metal", "mood": "chill", "energy": 0.95, "likes_acoustic": True},
        songs,
    )
    _print_trace(
        "Nonexistent Genre Ghost",
        {"genre": "vaporwave", "mood": "ecstatic", "energy": 1.0, "likes_acoustic": True},
        songs,
    )
    _print_trace(
        "High Energy Pop (clean profile, no branching expected)",
        {"genre": "pop", "mood": "happy", "energy": 0.8, "likes_acoustic": False},
        songs,
    )
    _print_trace(
        "Typo'd Reggae Fan (fuzzy match should repair both fields)",
        {"genre": "reggea", "mood": "happyy", "energy": 0.65, "likes_acoustic": True},
        songs,
    )


if __name__ == "__main__":
    stream_handler = logging.StreamHandler()
    stream_handler.setLevel(logging.WARNING)
    logging.basicConfig(
        level=logging.DEBUG,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.FileHandler("recommender.log"), stream_handler],
    )
    demo()
