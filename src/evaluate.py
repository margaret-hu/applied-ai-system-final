"""
Standalone reliability/evaluation harness for the Music Recommender Simulation.

Runs 8 predefined test cases - realistic profiles, adversarial edge cases,
and guardrail checks - against the live recommender, logs every run to
recommender.log, and prints a pass/fail summary with average confidence.

Usage:
    python -m src.evaluate
"""

import logging
import os
import tempfile

try:
    from .recommender import load_songs, recommend_songs, validate_user_prefs
except ImportError:
    from recommender import load_songs, recommend_songs, validate_user_prefs

logger = logging.getLogger("vibefinder.evaluate")

CATALOG_PATH = "data/songs.csv"


def _setup_logging() -> None:
    stream_handler = logging.StreamHandler()
    stream_handler.setLevel(logging.WARNING)
    logging.basicConfig(
        level=logging.DEBUG,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[
            logging.FileHandler("recommender.log"),
            stream_handler,
        ],
    )


def case_top_pick_matches(songs, name, prefs, expected_genre, expected_mood=None):
    """Realistic-profile / edge-case check: does the #1 pick match what was asked for?"""
    result = recommend_songs(prefs, songs, k=1)
    top_song, score, _explanation, confidence = result["recommendations"][0]

    passed = top_song["genre"] == expected_genre
    if expected_mood is not None:
        passed = passed and top_song["mood"] == expected_mood

    return {
        "name": name,
        "passed": passed,
        "confidence": confidence,
        "detail": (
            f"top pick={top_song['title']!r} ({top_song['genre']}/{top_song['mood']}) "
            f"score={score:.2f} confidence={confidence:.0f}%"
        ),
    }


def case_guardrail_flags(name, prefs, songs, must_contain):
    """Guardrail check: does validate_user_prefs raise the expected warning for bad input?"""
    warnings = validate_user_prefs(prefs, songs)
    passed = any(must_contain in w for w in warnings)
    return {
        "name": name,
        "passed": passed,
        "confidence": None,
        "detail": f"warnings={warnings}",
    }


def case_guardrails_do_not_block(name, prefs, songs):
    """Guardrail check: a flagged profile must still get scored, ranked, and returned."""
    result = recommend_songs(prefs, songs, k=5)
    passed = len(result["warnings"]) > 0 and len(result["recommendations"]) > 0
    return {
        "name": name,
        "passed": passed,
        "confidence": result["recommendations"][0][3] if result["recommendations"] else None,
        "detail": (
            f"{len(result['recommendations'])} recommendation(s) returned despite "
            f"{len(result['warnings'])} warning(s)"
        ),
    }


def case_malformed_row_is_skipped(name):
    """Data-validation check: a bad row is logged and skipped, good rows still load."""
    csv_body = (
        "id,title,artist,genre,mood,energy,tempo_bpm,valence,danceability,acousticness\n"
        "1,Good Song,Good Artist,pop,happy,0.80,120,0.80,0.80,0.20\n"
        "2,Bad Song,Bad Artist,pop,happy,1.75,120,0.80,0.80,0.20\n"  # energy out of [0,1] range
    )
    fd, path = tempfile.mkstemp(suffix=".csv")
    try:
        with os.fdopen(fd, "w", newline="", encoding="utf-8") as f:
            f.write(csv_body)
        songs = load_songs(path)
        passed = len(songs) == 1 and songs[0]["title"] == "Good Song"
        detail = f"loaded {len(songs)} song(s) from a 2-row file (1 good, 1 malformed)"
    finally:
        os.remove(path)

    return {"name": name, "passed": passed, "confidence": None, "detail": detail}


def run() -> list:
    _setup_logging()
    songs = load_songs(CATALOG_PATH)

    cases = [
        case_top_pick_matches(
            songs, "Realistic: High Energy Pop",
            {"genre": "pop", "mood": "happy", "energy": 0.8, "likes_acoustic": False},
            expected_genre="pop", expected_mood="happy",
        ),
        case_top_pick_matches(
            songs, "Realistic: Chill Lofi",
            {"genre": "lofi", "mood": "chill", "energy": 0.35, "likes_acoustic": True},
            expected_genre="lofi", expected_mood="chill",
        ),
        case_top_pick_matches(
            songs, "Realistic: Sad Acoustic Folk",
            {"genre": "folk", "mood": "sad", "energy": 0.3, "likes_acoustic": True},
            expected_genre="folk", expected_mood="sad",
        ),
        case_top_pick_matches(
            songs, "Edge case: Extreme Zero Energy Euphoria (genre still wins on a real value)",
            {"genre": "ambient", "mood": "euphoric", "energy": 0.0, "likes_acoustic": False},
            expected_genre="ambient",
        ),
        case_guardrail_flags(
            "Guardrail: Contradictory Chill Rager flags contradiction",
            {"genre": "metal", "mood": "chill", "energy": 0.95, "likes_acoustic": True},
            songs, must_contain="internally contradictory",
        ),
        case_guardrail_flags(
            "Guardrail: Nonexistent Genre Ghost flags unknown genre",
            {"genre": "vaporwave", "mood": "ecstatic", "energy": 1.0, "likes_acoustic": True},
            songs, must_contain="does not match any genre",
        ),
        case_guardrails_do_not_block(
            "Guardrail: flags do not block recommendations",
            {"genre": "metal", "mood": "chill", "energy": 0.95, "likes_acoustic": True},
            songs,
        ),
        case_malformed_row_is_skipped(
            "Data validation: malformed CSV row is skipped, not fatal",
        ),
    ]

    passed_count = sum(1 for c in cases if c["passed"])
    confidences = [c["confidence"] for c in cases if c["confidence"] is not None]
    avg_confidence = sum(confidences) / len(confidences) if confidences else 0.0

    print("\n=== VibeFinder Reliability Evaluation ===\n")
    for c in cases:
        status = "PASS" if c["passed"] else "FAIL"
        print(f"[{status}] {c['name']}")
        print(f"       {c['detail']}")
        logger.info("evaluate case=%r passed=%s detail=%s", c["name"], c["passed"], c["detail"])

    print(f"\n{passed_count}/{len(cases)} cases passed. Average confidence (scored cases): {avg_confidence:.1f}%")
    logger.info("evaluate summary: %d/%d passed, avg_confidence=%.1f%%", passed_count, len(cases), avg_confidence)

    return cases


if __name__ == "__main__":
    run()
