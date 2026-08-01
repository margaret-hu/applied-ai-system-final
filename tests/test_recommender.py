import pytest

from src.recommender import (
    Song,
    UserProfile,
    Recommender,
    load_songs,
    recommend_songs,
    validate_user_prefs,
    score_song,
    compute_confidence,
)

def make_small_recommender() -> Recommender:
    songs = [
        Song(
            id=1,
            title="Test Pop Track",
            artist="Test Artist",
            genre="pop",
            mood="happy",
            energy=0.8,
            tempo_bpm=120,
            valence=0.9,
            danceability=0.8,
            acousticness=0.2,
        ),
        Song(
            id=2,
            title="Chill Lofi Loop",
            artist="Test Artist",
            genre="lofi",
            mood="chill",
            energy=0.4,
            tempo_bpm=80,
            valence=0.6,
            danceability=0.5,
            acousticness=0.9,
        ),
    ]
    return Recommender(songs)


def test_recommend_returns_songs_sorted_by_score():
    user = UserProfile(
        favorite_genre="pop",
        favorite_mood="happy",
        target_energy=0.8,
        likes_acoustic=False,
    )
    rec = make_small_recommender()
    results = rec.recommend(user, k=2)

    assert len(results) == 2
    # Starter expectation: the pop, happy, high energy song should score higher
    assert results[0].genre == "pop"
    assert results[0].mood == "happy"


def make_full_recommender() -> Recommender:
    """Builds a recommender with one distinct song per sample profile's genre/mood pair."""
    songs = [
        Song(id=1, title="Storm Runner", artist="Voltline", genre="rock", mood="intense", energy=0.91, tempo_bpm=152, valence=0.48, danceability=0.66, acousticness=0.10),
        Song(id=2, title="Midnight Coding", artist="LoRoom", genre="lofi", mood="chill", energy=0.42, tempo_bpm=78, valence=0.56, danceability=0.62, acousticness=0.71),
        Song(id=3, title="Sunrise City", artist="Neon Echo", genre="pop", mood="happy", energy=0.82, tempo_bpm=118, valence=0.84, danceability=0.79, acousticness=0.18),
        Song(id=4, title="Midnight Roses", artist="Sol del Barrio", genre="salsa", mood="romantic", energy=0.84, tempo_bpm=176, valence=0.88, danceability=0.93, acousticness=0.32),
        Song(id=5, title="Clair de Lune", artist="Claude Debussy", genre="classical", mood="melancholic", energy=0.30, tempo_bpm=66, valence=0.34, danceability=0.18, acousticness=0.94),
        Song(id=6, title="Iron Rebellion", artist="Black Forge", genre="metal", mood="angry", energy=0.95, tempo_bpm=168, valence=0.18, danceability=0.32, acousticness=0.05),
        Song(id=7, title="Backroad Letters", artist="Willow & Pine", genre="country", mood="nostalgic", energy=0.48, tempo_bpm=84, valence=0.58, danceability=0.52, acousticness=0.88),
        Song(id=8, title="Starlight Surge", artist="Aurora Pulse", genre="EDM", mood="euphoric", energy=0.94, tempo_bpm=132, valence=0.90, danceability=0.82, acousticness=0.04),
        Song(id=9, title="Island Sidewalks", artist="Coral Roots", genre="reggae", mood="playful", energy=0.68, tempo_bpm=88, valence=0.82, danceability=0.84, acousticness=0.55),
        Song(id=10, title="Autumn Window", artist="Maple & Hollow", genre="folk", mood="sad", energy=0.32, tempo_bpm=72, valence=0.28, danceability=0.38, acousticness=0.94),
    ]
    return Recommender(songs)


SAMPLE_USER_PROFILES = [
    pytest.param({"favorite_genre": "rock", "favorite_mood": "intense", "target_energy": 0.9, "likes_acoustic": False}, "rock", "intense", id="intense-rock"),
    pytest.param({"favorite_genre": "lofi", "favorite_mood": "chill", "target_energy": 0.35, "likes_acoustic": True}, "lofi", "chill", id="chill-lofi"),
    pytest.param({"favorite_genre": "pop", "favorite_mood": "happy", "target_energy": 0.8, "likes_acoustic": False}, "pop", "happy", id="happy-pop"),
    pytest.param({"favorite_genre": "salsa", "favorite_mood": "romantic", "target_energy": 0.8, "likes_acoustic": False}, "salsa", "romantic", id="romantic-salsa"),
    pytest.param({"favorite_genre": "classical", "favorite_mood": "melancholic", "target_energy": 0.3, "likes_acoustic": True}, "classical", "melancholic", id="melancholic-classical"),
    pytest.param({"favorite_genre": "metal", "favorite_mood": "angry", "target_energy": 0.95, "likes_acoustic": False}, "metal", "angry", id="angry-metal"),
    pytest.param({"favorite_genre": "country", "favorite_mood": "nostalgic", "target_energy": 0.45, "likes_acoustic": True}, "country", "nostalgic", id="nostalgic-country"),
    pytest.param({"favorite_genre": "EDM", "favorite_mood": "euphoric", "target_energy": 0.9, "likes_acoustic": False}, "EDM", "euphoric", id="euphoric-edm"),
    pytest.param({"favorite_genre": "reggae", "favorite_mood": "playful", "target_energy": 0.65, "likes_acoustic": True}, "reggae", "playful", id="playful-reggae"),
    pytest.param({"favorite_genre": "folk", "favorite_mood": "sad", "target_energy": 0.3, "likes_acoustic": True}, "folk", "sad", id="sad-folk"),
]


@pytest.mark.parametrize("profile_kwargs, expected_genre, expected_mood", SAMPLE_USER_PROFILES)
def test_recommend_top_result_matches_profile(profile_kwargs, expected_genre, expected_mood):
    """Checks that the top recommendation's genre and mood match each sample profile's preferences."""
    user = UserProfile(**profile_kwargs)
    rec = make_full_recommender()
    results = rec.recommend(user, k=1)

    assert results[0].genre == expected_genre
    assert results[0].mood == expected_mood


def test_explain_recommendation_returns_non_empty_string():
    user = UserProfile(
        favorite_genre="pop",
        favorite_mood="happy",
        target_energy=0.8,
        likes_acoustic=False,
    )
    rec = make_small_recommender()
    song = rec.songs[0]

    explanation = rec.explain_recommendation(user, song)
    assert isinstance(explanation, str)
    assert explanation.strip() != ""


# --- Adversarial edge-case profiles ---------------------------------------
# These probe scoring/guardrail robustness with internally contradictory or 
# out-of-distribution preferences, rather than realistic taste profiles.

@pytest.fixture(scope="module")
def full_catalog():
    return load_songs("data/songs.csv")


def test_contradictory_chill_rager_flagged_but_still_ranks(full_catalog):
    """metal genre + chill mood + energy 0.95 is internally contradictory -
    the guardrail should flag it, but the recommender still scores and ranks
    normally (flag, don't block)."""
    prefs = {"genre": "metal", "mood": "chill", "energy": 0.95, "likes_acoustic": True}

    warnings = validate_user_prefs(prefs, full_catalog)
    assert any("internally contradictory" in w for w in warnings)

    result = recommend_songs(prefs, full_catalog, k=5)
    assert result["warnings"] == warnings
    assert len(result["recommendations"]) == 5

    top_song, top_score, _explanation, top_confidence = result["recommendations"][0]
    # Genre + energy match land it #1 on paper, even though mood is the
    # opposite of "chill" - mood is a bonus, not a hard constraint.
    assert top_song["title"] == "Iron Rebellion"
    assert top_confidence == 50.0


def test_extreme_zero_energy_euphoria_falls_back_to_real_signals(full_catalog):
    """An extreme-but-valid energy value (0.0) shouldn't break scoring - genre
    match still wins even at the edge of the valid range."""
    prefs = {"genre": "ambient", "mood": "euphoric", "energy": 0.0, "likes_acoustic": False}

    warnings = validate_user_prefs(prefs, full_catalog)
    assert any("internally contradictory" in w for w in warnings)  # euphoric + energy 0.0

    result = recommend_songs(prefs, full_catalog, k=5)
    top_song, top_score, _explanation, top_confidence = result["recommendations"][0]
    assert top_song["title"] == "Spacewalk Thoughts"
    assert top_song["genre"] == "ambient"
    assert top_confidence == 50.0


def test_nonexistent_genre_ghost_flags_both_unknown_signals(full_catalog):
    """A genre/mood that doesn't exist anywhere in the catalog should be
    flagged, not silently scored as if it were just 'no preference'."""
    prefs = {"genre": "vaporwave", "mood": "ecstatic", "energy": 1.0, "likes_acoustic": True}

    warnings = validate_user_prefs(prefs, full_catalog)
    assert any("does not match any genre" in w for w in warnings)
    assert any("does not match any mood" in w for w in warnings)

    result = recommend_songs(prefs, full_catalog, k=5)
    # Guardrails flag, they never block - recommendations still come back.
    assert len(result["recommendations"]) == 5

    # With genre and mood both unmatched, only the energy signal can score.
    _top_song, _top_score, _explanation, top_confidence = result["recommendations"][0]
    assert top_confidence == 25.0


# --- Guardrail unit tests (validate_user_prefs) ---------------------------
# Direct tests of the guardrail function itself, isolated from full scoring,
# so the flagging rules stay correct even if scoring/ranking changes later.

def test_valid_profile_has_no_warnings(full_catalog):
    prefs = {"genre": "pop", "mood": "happy", "energy": 0.8, "likes_acoustic": False}
    assert validate_user_prefs(prefs, full_catalog) == []


def test_energy_above_valid_range_is_flagged(full_catalog):
    prefs = {"genre": "pop", "mood": "happy", "energy": 1.5, "likes_acoustic": False}
    warnings = validate_user_prefs(prefs, full_catalog)
    assert any("outside the expected [0, 1] range" in w for w in warnings)


def test_energy_below_valid_range_is_flagged(full_catalog):
    prefs = {"genre": "pop", "mood": "happy", "energy": -0.2, "likes_acoustic": False}
    warnings = validate_user_prefs(prefs, full_catalog)
    assert any("outside the expected [0, 1] range" in w for w in warnings)


def test_empty_genre_is_treated_as_no_preference_not_invalid(full_catalog):
    """An empty favorite_genre means 'no opinion', not 'unrecognized genre' -
    it should not be flagged as an unknown-genre warning."""
    prefs = {"genre": "", "mood": "happy", "energy": 0.8, "likes_acoustic": False}
    assert validate_user_prefs(prefs, full_catalog) == []


def test_empty_mood_is_treated_as_no_preference_not_invalid(full_catalog):
    """Same as above, for favorite_mood."""
    prefs = {"genre": "pop", "mood": "", "energy": 0.8, "likes_acoustic": False}
    assert validate_user_prefs(prefs, full_catalog) == []


def test_non_string_genre_is_coerced_without_crashing(full_catalog):
    """A non-string genre (e.g. a stray int from a bad form submission) should
    be coerced to text and flagged, not raise a TypeError/AttributeError."""
    prefs = {"genre": 123, "mood": "happy", "energy": 0.8, "likes_acoustic": False}
    warnings = validate_user_prefs(prefs, full_catalog)
    assert any("'123'" in w and "does not match any genre" in w for w in warnings)


# --- compute_confidence unit tests -----------------------------------------

def test_compute_confidence_no_reasons_is_zero():
    assert compute_confidence([]) == 0.0


def test_compute_confidence_all_four_reasons_is_100():
    assert compute_confidence(["genre", "mood", "energy", "acoustic"]) == 100.0


# --- score_song unit tests ---------------------------------------------------

def test_score_song_genre_and_mood_matching_is_case_insensitive():
    user_prefs = {"genre": "pop", "mood": "happy", "energy": 0.8, "likes_acoustic": False}
    song = {"genre": "POP", "mood": "Happy", "energy": 0.8, "acousticness": 0.1}

    _score, reasons = score_song(user_prefs, song)

    assert any("genre" in r for r in reasons)
    assert any("mood" in r for r in reasons)


# --- Recommender OOP-API parity: check_profile / confidence_for ------------

def test_check_profile_flags_unknown_genre():
    rec = make_full_recommender()
    user = UserProfile(favorite_genre="vaporwave", favorite_mood="happy", target_energy=0.5, likes_acoustic=False)

    warnings = rec.check_profile(user)

    assert any("does not match any genre" in w for w in warnings)


def test_confidence_for_full_match_is_100():
    rec = make_small_recommender()
    user = UserProfile(favorite_genre="pop", favorite_mood="happy", target_energy=0.8, likes_acoustic=False)
    song = rec.songs[0]  # Test Pop Track: pop/happy, energy 0.8, acousticness 0.2

    assert rec.confidence_for(user, song) == 100.0


# --- recommend_songs (functional API) positive-path ------------------------

def test_recommend_songs_returns_sorted_top_k():
    songs = [
        {"id": 1, "title": "A", "artist": "X", "genre": "pop", "mood": "happy", "energy": 0.8, "tempo_bpm": 120, "valence": 0.5, "danceability": 0.5, "acousticness": 0.2},
        {"id": 2, "title": "B", "artist": "X", "genre": "lofi", "mood": "chill", "energy": 0.3, "tempo_bpm": 80, "valence": 0.5, "danceability": 0.5, "acousticness": 0.8},
        {"id": 3, "title": "C", "artist": "X", "genre": "pop", "mood": "sad", "energy": 0.5, "tempo_bpm": 100, "valence": 0.5, "danceability": 0.5, "acousticness": 0.5},
    ]
    prefs = {"genre": "pop", "mood": "happy", "energy": 0.8, "likes_acoustic": False}

    result = recommend_songs(prefs, songs, k=2)

    assert len(result["recommendations"]) == 2
    top_song, _score, _explanation, _confidence = result["recommendations"][0]
    assert top_song["title"] == "A"
    assert result["warnings"] == []


def test_recommend_k_larger_than_catalog_returns_all():
    user = UserProfile(favorite_genre="pop", favorite_mood="happy", target_energy=0.8, likes_acoustic=False)
    rec = make_small_recommender()

    results = rec.recommend(user, k=10)

    assert len(results) == 2


# --- explain_recommendation fallback text -----------------------------------

def test_explain_recommendation_no_match_returns_fallback_text():
    user = UserProfile(favorite_genre="pop", favorite_mood="happy", target_energy=0.8, likes_acoustic=False)
    song = Song(
        id=99, title="No Match", artist="Nobody", genre="jazz", mood="melancholic",
        energy=0.1, tempo_bpm=90, valence=0.5, danceability=0.5, acousticness=0.5,
    )
    rec = Recommender([song])

    explanation = rec.explain_recommendation(user, song)

    assert explanation == "No strong match with your stated preferences."


# --- load_songs data-validation unit tests ----------------------------------

def test_load_songs_raises_on_missing_column(tmp_path):
    csv_path = tmp_path / "songs.csv"
    csv_path.write_text(
        "id,title,artist,genre,energy,tempo_bpm,valence,danceability,acousticness\n"
        "1,Test,Artist,pop,0.8,120,0.5,0.5,0.2\n",
        encoding="utf-8",
    )  # missing the "mood" column

    with pytest.raises(ValueError):
        load_songs(str(csv_path))


def test_load_songs_skips_malformed_row(tmp_path):
    csv_path = tmp_path / "songs.csv"
    csv_path.write_text(
        "id,title,artist,genre,mood,energy,tempo_bpm,valence,danceability,acousticness\n"
        "1,Good Song,Artist,pop,happy,0.8,120,0.5,0.5,0.2\n"
        "2,Bad Song,Artist,pop,happy,1.75,120,0.5,0.5,0.2\n",  # energy out of [0, 1] range
        encoding="utf-8",
    )

    songs = load_songs(str(csv_path))

    assert len(songs) == 1
    assert songs[0]["title"] == "Good Song"


def test_load_songs_skips_duplicate_id(tmp_path):
    csv_path = tmp_path / "songs.csv"
    csv_path.write_text(
        "id,title,artist,genre,mood,energy,tempo_bpm,valence,danceability,acousticness\n"
        "1,First Song,Artist,pop,happy,0.8,120,0.5,0.5,0.2\n"
        "1,Second Song,Artist,lofi,chill,0.3,80,0.5,0.5,0.8\n",
        encoding="utf-8",
    )

    songs = load_songs(str(csv_path))

    assert len(songs) == 1
    assert songs[0]["title"] == "First Song"


def test_load_songs_loads_valid_rows_with_no_skips(tmp_path):
    csv_path = tmp_path / "songs.csv"
    csv_path.write_text(
        "id,title,artist,genre,mood,energy,tempo_bpm,valence,danceability,acousticness\n"
        "1,First Song,Artist,pop,happy,0.8,120,0.5,0.5,0.2\n"
        "2,Second Song,Artist,lofi,chill,0.3,80,0.5,0.5,0.8\n",
        encoding="utf-8",
    )

    songs = load_songs(str(csv_path))

    assert len(songs) == 2
    assert songs[0] == {
        "id": 1, "title": "First Song", "artist": "Artist", "genre": "pop", "mood": "happy",
        "energy": 0.8, "tempo_bpm": 120.0, "valence": 0.5, "danceability": 0.5, "acousticness": 0.2,
    }
