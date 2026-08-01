import csv
import logging
from typing import List, Dict, Tuple, Optional
from dataclasses import dataclass, asdict

logger = logging.getLogger(__name__)

# --- Scoring recipe -------------------------------------------------------
# Genre match:        +2.0 (strongest signal - genres are mostly unique per song)
# Mood match:         +1.0 (secondary signal, more situational than genre)
# Energy similarity:  +0.0 to +1.5, scaled by how close the song's energy is
#                     to the user's target energy
# Acousticness fit:   +0.5 flat bonus when the song's acousticness lines up
#                     with the user's likes_acoustic preference
GENRE_MATCH_POINTS = 2.0
MOOD_MATCH_POINTS = 1.0
ENERGY_MAX_POINTS = 1.5
ACOUSTIC_FIT_POINTS = 0.5
ACOUSTIC_HIGH_THRESHOLD = 0.6
ACOUSTIC_LOW_THRESHOLD = 0.4

# --- Reliability guardrails ------------------------------------------------
# These flag (never block) a user profile that looks malformed or internally
# contradictory. A flagged profile still gets scored and ranked normally -
# see model_card.md's "Contradictory Chill Rager" / "Nonexistent Genre Ghost"
# cases for why silently scoring these without comment is misleading.
REQUIRED_SONG_COLUMNS = {
    "id", "title", "artist", "genre", "mood",
    "energy", "tempo_bpm", "valence", "danceability", "acousticness",
}
UNIT_RANGE_FIELDS = ("energy", "valence", "danceability", "acousticness")

# Moods whose plain-English meaning implies an energy level; used only to
# flag a profile as *possibly* self-contradictory, e.g. mood="chill" with
# target_energy=0.95. Heuristic, not exhaustive.
LOW_ENERGY_MOODS = {"chill", "relaxed", "calm", "sad", "melancholic", "mellow"}
HIGH_ENERGY_MOODS = {"angry", "intense", "energetic", "euphoric", "excited", "aggressive"}
LOW_ENERGY_MOOD_CEILING = 0.75
HIGH_ENERGY_MOOD_FLOOR = 0.25


@dataclass
class Song:
    """
    Represents a song and its attributes.
    Required by tests/test_recommender.py
    """
    id: int
    title: str
    artist: str
    genre: str
    mood: str
    energy: float
    tempo_bpm: float
    valence: float
    danceability: float
    acousticness: float

@dataclass
class UserProfile:
    """
    Represents a user's taste preferences.
    Required by tests/test_recommender.py
    """
    favorite_genre: str
    favorite_mood: str
    target_energy: float
    likes_acoustic: bool


def _format_explanation(reasons: List[str]) -> str:
    """Turns the reason phrases from score_song() into one human-readable sentence."""
    if not reasons:
        return "No strong match with your stated preferences."
    text = "; ".join(reasons)
    return text[0].upper() + text[1:] + "."


def compute_confidence(reasons: List[str]) -> float:
    """
    Confidence = how many of the 4 signal categories (genre, mood, energy,
    acousticness) actually contributed points, out of 4, as a percentage.
    A song matching all 4 signals is 100% confident; matching none is 0%.
    This is deliberately coarser than the raw score - it tells the user how
    much of their stated taste was actually used, not just how high the
    number is.
    """
    return round(len(reasons) / 4 * 100, 1)


def validate_user_prefs(user_prefs: Dict, songs: List[Dict]) -> List[str]:
    """
    Flags (does not block) a user profile that looks malformed or internally
    contradictory. Recommendations still get computed and returned for a
    flagged profile - see model_card.md's "Contradictory Chill Rager" and
    "Nonexistent Genre Ghost" cases for why silently scoring these without
    comment is misleading to the listener.
    """
    warnings: List[str] = []

    genre = str(user_prefs.get("genre", "")).strip()
    mood = str(user_prefs.get("mood", "")).strip()
    energy = user_prefs.get("energy", 0.5)

    catalog_genres = {s["genre"].strip().lower() for s in songs}
    catalog_moods = {s["mood"].strip().lower() for s in songs}

    if genre and genre.lower() not in catalog_genres:
        warnings.append(
            f"favorite_genre '{genre}' does not match any genre in the catalog; "
            "genre points will always be 0 for this profile"
        )

    if mood and mood.lower() not in catalog_moods:
        warnings.append(
            f"favorite_mood '{mood}' does not match any mood in the catalog; "
            "mood points will always be 0 for this profile"
        )

    if not isinstance(energy, (int, float)) or not (0.0 <= energy <= 1.0):
        warnings.append(f"target_energy {energy!r} is outside the expected [0, 1] range")
    else:
        mood_lower = mood.lower()
        if mood_lower in LOW_ENERGY_MOODS and energy > LOW_ENERGY_MOOD_CEILING:
            warnings.append(
                f"favorite_mood '{mood}' usually implies low energy, but target_energy "
                f"is {energy} - this profile may be internally contradictory"
            )
        if mood_lower in HIGH_ENERGY_MOODS and energy < HIGH_ENERGY_MOOD_FLOOR:
            warnings.append(
                f"favorite_mood '{mood}' usually implies high energy, but target_energy "
                f"is {energy} - this profile may be internally contradictory"
            )

    return warnings


class Recommender:
    """
    OOP implementation of the recommendation logic.
    Required by tests/test_recommender.py
    """
    def __init__(self, songs: List[Song]):
        self.songs = songs

    def _score_song(self, user: UserProfile, song: Song) -> Tuple[float, List[str]]:
        """Adapts a UserProfile/Song pair into the dict shape score_song() expects."""
        user_prefs = {
            "genre": user.favorite_genre,
            "mood": user.favorite_mood,
            "energy": user.target_energy,
            "likes_acoustic": user.likes_acoustic,
        }
        return score_song(user_prefs, asdict(song))

    def recommend(self, user: UserProfile, k: int = 5) -> List[Song]:
        """Scores every song against the user's profile and returns the top k, highest-scoring first."""
        scored = [(self._score_song(user, song)[0], song) for song in self.songs]
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [song for _, song in scored[:k]]

    def explain_recommendation(self, user: UserProfile, song: Song) -> str:
        """Returns a human-readable sentence explaining why a song scored the way it did."""
        _, reasons = self._score_song(user, song)
        return _format_explanation(reasons)

    def confidence_for(self, user: UserProfile, song: Song) -> float:
        """Returns the 0-100 confidence score for a single user/song pairing."""
        _, reasons = self._score_song(user, song)
        return compute_confidence(reasons)

    def check_profile(self, user: UserProfile) -> List[str]:
        """Runs the reliability guardrails against a user profile; flags, does not block."""
        user_prefs = {
            "genre": user.favorite_genre,
            "mood": user.favorite_mood,
            "energy": user.target_energy,
            "likes_acoustic": user.likes_acoustic,
        }
        return validate_user_prefs(user_prefs, [asdict(song) for song in self.songs])

def load_songs(csv_path: str) -> List[Dict]:
    """
    Loads songs from a CSV file.
    Required by src/main.py

    Malformed rows (bad types, out-of-range values, duplicate ids, empty
    text fields) are logged and skipped rather than crashing the whole load,
    since one bad row shouldn't take down the entire catalog. A missing
    required column is fatal - there's no safe way to guess the file's shape.
    """
    songs: List[Dict] = []
    seen_ids = set()
    skipped = 0

    with open(csv_path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)

        missing_columns = REQUIRED_SONG_COLUMNS - set(reader.fieldnames or [])
        if missing_columns:
            raise ValueError(f"{csv_path} is missing required column(s): {sorted(missing_columns)}")

        for line_num, row in enumerate(reader, start=2):  # header occupies line 1
            try:
                song = {
                    "id": int(row["id"]),
                    "title": row["title"].strip(),
                    "artist": row["artist"].strip(),
                    "genre": row["genre"].strip(),
                    "mood": row["mood"].strip(),
                    "energy": float(row["energy"]),
                    "tempo_bpm": float(row["tempo_bpm"]),
                    "valence": float(row["valence"]),
                    "danceability": float(row["danceability"]),
                    "acousticness": float(row["acousticness"]),
                }

                if not song["title"] or not song["artist"] or not song["genre"] or not song["mood"]:
                    raise ValueError("title, artist, genre, and mood must not be empty")

                for field in UNIT_RANGE_FIELDS:
                    if not (0.0 <= song[field] <= 1.0):
                        raise ValueError(f"{field}={song[field]} is outside the expected [0, 1] range")

                if song["tempo_bpm"] <= 0:
                    raise ValueError(f"tempo_bpm={song['tempo_bpm']} must be positive")

                if song["id"] in seen_ids:
                    raise ValueError(f"duplicate id {song['id']}")
                seen_ids.add(song["id"])

                songs.append(song)

            except (ValueError, KeyError) as e:
                skipped += 1
                logger.error("Skipping malformed row %d in %s: %s", line_num, csv_path, e)

    logger.info("Loaded %d song(s) from %s (%d row(s) skipped)", len(songs), csv_path, skipped)
    return songs

def score_song(user_prefs: Dict, song: Dict) -> Tuple[float, List[str]]:
    """
    Scores a single song against user preferences.
    Required by recommend_songs() and src/main.py

    This is the single source of truth for the scoring recipe; Recommender
    (the OOP/dataclass API) adapts its inputs into dicts and delegates here
    too, so the two APIs can't drift apart.
    """
    genre = song["genre"]
    mood = song["mood"]
    energy = song["energy"]
    acousticness = song["acousticness"]
    favorite_genre = user_prefs.get("genre", "")
    favorite_mood = user_prefs.get("mood", "")
    target_energy = user_prefs.get("energy", 0.5)
    likes_acoustic = user_prefs.get("likes_acoustic", False)

    score = 0.0
    reasons: List[str] = []

    if genre.strip().lower() == favorite_genre.strip().lower():
        score += GENRE_MATCH_POINTS
        reasons.append(f"genre ({genre}) match (+{GENRE_MATCH_POINTS:.2f})")

    if mood.strip().lower() == favorite_mood.strip().lower():
        score += MOOD_MATCH_POINTS
        reasons.append(f"mood ({mood}) match (+{MOOD_MATCH_POINTS:.2f})")

    energy_diff = abs(energy - target_energy)
    energy_points = max(0.0, ENERGY_MAX_POINTS * (1 - energy_diff))
    score += energy_points
    if energy_diff <= 0.15:
        reasons.append(f"energy ({energy:.2f} vs {target_energy:.2f}) close match (+{energy_points:.2f})")
    elif energy_diff <= 0.35:
        reasons.append(f"energy ({energy:.2f} vs {target_energy:.2f}) reasonable match (+{energy_points:.2f})")

    if likes_acoustic and acousticness >= ACOUSTIC_HIGH_THRESHOLD:
        score += ACOUSTIC_FIT_POINTS
        reasons.append(f"acoustic ({acousticness:.2f}) fit (+{ACOUSTIC_FIT_POINTS:.2f})")
    elif not likes_acoustic and acousticness <= ACOUSTIC_LOW_THRESHOLD:
        score += ACOUSTIC_FIT_POINTS
        reasons.append(f"non-acoustic ({acousticness:.2f}) fit (+{ACOUSTIC_FIT_POINTS:.2f})")

    return round(score, 2), reasons

def recommend_songs(user_prefs: Dict, songs: List[Dict], k: int = 5) -> Dict:
    """
    Functional implementation of the recommendation logic.
    Required by src/main.py

    Returns a dict:
      - "recommendations": top-k list of (song, score, explanation, confidence)
      - "warnings": guardrail flags about user_prefs (profile is still scored
        and ranked normally - flagging never blocks a recommendation)
    """
    warnings = validate_user_prefs(user_prefs, songs)
    for warning in warnings:
        logger.warning("Guardrail flag for profile %s: %s", user_prefs, warning)

    scored = []
    for song in songs:
        score, reasons = score_song(user_prefs, song)
        confidence = compute_confidence(reasons)
        explanation = _format_explanation(reasons)
        scored.append((song, score, explanation, confidence))

    scored.sort(key=lambda item: item[1], reverse=True)
    top = scored[:k]

    if top:
        top_song, top_score, _, top_confidence = top[0]
        logger.info(
            "recommend_songs profile=%s -> top_pick=%r score=%.2f confidence=%.0f%% warnings=%d",
            user_prefs, top_song["title"], top_score, top_confidence, len(warnings),
        )
    else:
        logger.info("recommend_songs profile=%s -> no songs to recommend", user_prefs)

    return {"recommendations": top, "warnings": warnings}
