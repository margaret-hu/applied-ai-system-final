import pytest

from src.agent import (
    tool_fuzzy_match,
    tool_reweight_trusting_energy,
    plan_and_recommend,
)
from src.recommender import load_songs


@pytest.fixture(scope="module")
def songs():
    return load_songs("data/songs.csv")


def test_clean_profile_takes_one_step_path(songs):
    profile = {"genre": "pop", "mood": "happy", "energy": 0.8, "likes_acoustic": False}
    outcome = plan_and_recommend(profile, songs)

    actions = [step["action"] for step in outcome["trace"]]
    assert actions == ["validate_user_prefs", "tool_score(original profile)", "decide"]
    assert outcome["recommendations"][0][0]["genre"] == "pop"


def test_contradictory_profile_tries_reweighted_interpretation(songs):
    profile = {"genre": "metal", "mood": "chill", "energy": 0.95, "likes_acoustic": True}
    outcome = plan_and_recommend(profile, songs)

    actions = [step["action"] for step in outcome["trace"]]
    assert any("tool_reweight_trusting_energy" in a for a in actions)
    assert sum(1 for a in actions if a.startswith("tool_score")) == 2


def test_typo_triggers_fuzzy_match_and_wins_on_score(songs):
    profile = {"genre": "reggea", "mood": "happyy", "energy": 0.65, "likes_acoustic": True}
    outcome = plan_and_recommend(profile, songs)

    actions = [step["action"] for step in outcome["trace"]]
    assert any("tool_fuzzy_match" in a for a in actions)

    decide_step = outcome["trace"][-1]
    assert "fuzzy_matched" in decide_step["result"]
    # the repaired profile should have actually found the real reggae song
    assert outcome["recommendations"][0][0]["genre"] == "reggae"


def test_unmatchable_genre_declines_to_guess(songs):
    profile = {"genre": "vaporwave", "mood": "ecstatic", "energy": 1.0, "likes_acoustic": True}
    outcome = plan_and_recommend(profile, songs)

    decide_step = outcome["trace"][-1]
    assert "primary" in decide_step["result"]


def test_reweight_tool_drops_conflicting_mood_only():
    profile = {"genre": "metal", "mood": "chill", "energy": 0.95, "likes_acoustic": True}
    repaired = tool_reweight_trusting_energy(profile)
    assert repaired["mood"] == ""
    assert repaired["genre"] == "metal"
    assert repaired["energy"] == 0.95


def test_fuzzy_match_returns_none_when_nothing_close(songs):
    profile = {"genre": "zzznotarealgenre", "mood": "zzznotarealmood", "energy": 0.5, "likes_acoustic": False}
    assert tool_fuzzy_match(profile, songs) is None


def test_fuzzy_match_leaves_correct_fields_untouched(songs):
    profile = {"genre": "reggea", "mood": "happy", "energy": 0.65, "likes_acoustic": True}
    repaired = tool_fuzzy_match(profile, songs)
    assert repaired["genre"] == "reggae"
    assert repaired["mood"] == "happy"
