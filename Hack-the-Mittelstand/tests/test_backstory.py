"""Tests für backstory_builder + backstory_schema.

Aufteilung:
  - Unit-Tests auf den Parser-/Heuristik-Helpern (kein CSV nötig)
  - Integration-Test, der gegen die echten CSVs in data/raw/ läuft.
    Wird übersprungen, wenn die Dateien fehlen (Hackathon-Setup-tolerant).
"""

from __future__ import annotations

import json
import math
from datetime import datetime
from pathlib import Path

import pytest

from src.story.backstory_builder import (
    DEFAULT_RAW_DIR,
    _default_paths,
    _form_trend,
    _map_gender,
    _to_date,
    _to_float,
    _to_int,
    _to_place,
    _track_match,
    build_backstory,
)
from src.story.backstory_schema import BackstoryPackage


# ---------------------------------------------------------------------------
# Unit-Tests — Parser
# ---------------------------------------------------------------------------

class TestParsers:
    def test_to_float_handles_german_decimal(self):
        assert _to_float("57,5") == 57.5

    def test_to_float_handles_int_string(self):
        assert _to_float("1090") == 1090.0

    def test_to_float_returns_none_for_empty(self):
        assert _to_float("") is None
        assert _to_float(None) is None
        assert _to_float(float("nan")) is None
        assert _to_float("nan") is None

    def test_to_float_extracts_number_with_unit(self):
        # "5000 EUR" → 5000.0
        assert _to_float("5000 EUR") == 5000.0

    def test_to_int_floors(self):
        assert _to_int("12") == 12
        assert _to_int(12.7) == 12
        assert _to_int(None) is None

    def test_to_place_handles_unpl(self):
        assert _to_place("unpl.") is None
        assert _to_place("unpl") is None
        assert _to_place("6") == 6
        assert _to_place(float("nan")) is None

    def test_to_date_parses_iso_and_datetime(self):
        assert _to_date("2024-08-03") == datetime(2024, 8, 3)
        assert _to_date("2024-08-03 14:00:00.000") == datetime(2024, 8, 3, 14, 0)
        assert _to_date("") is None
        assert _to_date(None) is None


# ---------------------------------------------------------------------------
# Unit-Tests — Heuristiken
# ---------------------------------------------------------------------------

class TestHeuristics:
    def test_track_match_normalizes_umlauts(self):
        assert _track_match("Düsseldorf", "Dusseldorf") is True
        assert _track_match("Köln", "koeln") is False  # nur accent-strip, keine Transliteration
        assert _track_match("Köln", "Köln") is True

    def test_track_match_handles_none(self):
        assert _track_match(None, "Düsseldorf") is False
        assert _track_match("Düsseldorf", None) is False

    def test_form_trend_unknown_for_too_few_results(self):
        assert _form_trend([1, 2]) == "unknown"

    def test_form_trend_improving(self):
        # recent (first half): [1,2] avg 1.5; older: [5,7,8] avg 6.67 → improving
        assert _form_trend([1, 2, 5, 7, 8]) == "improving"

    def test_form_trend_declining(self):
        # recent: [7,8] avg 7.5; older: [1,2,3] avg 2 → declining
        assert _form_trend([7, 8, 1, 2, 3]) == "declining"

    def test_form_trend_stable(self):
        assert _form_trend([3, 3, 3, 3, 3]) == "stable"

    def test_map_gender(self):
        assert _map_gender("S") == "Stute"
        assert _map_gender("W") == "Wallach"
        assert _map_gender("H") == "Hengst"
        assert _map_gender("X") is None
        assert _map_gender(None) is None
        assert _map_gender(float("nan")) is None


# ---------------------------------------------------------------------------
# Integration-Test gegen echte CSVs
# ---------------------------------------------------------------------------

REQUIRED_CSVS = ["race.csv", "runner.csv", "horse.csv", "rider.csv", "horse_performance.csv"]


def _csvs_present() -> bool:
    return all((DEFAULT_RAW_DIR / name).exists() for name in REQUIRED_CSVS)


@pytest.mark.skipif(not _csvs_present(), reason="data/raw/ CSVs fehlen — Integration übersprungen")
class TestIntegrationRace2655216:
    """Bekanntes Rennen: Syoss-Rennen, Düsseldorf 25.04.2026, Sieger North Fire."""

    @pytest.fixture(scope="class")
    def pkg(self) -> BackstoryPackage:
        return build_backstory(race_id=2655216, **_default_paths())

    def test_race_meta_basics(self, pkg: BackstoryPackage):
        assert pkg.race_meta.race_id == 2655216
        assert "Syoss" in (pkg.race_meta.title or "")
        assert pkg.race_meta.track == "Düsseldorf"
        assert pkg.race_meta.distance_m == 2100
        assert pkg.race_meta.surface == "Grasbahn"
        assert pkg.race_meta.runner_count == 10

    def test_top3_in_correct_order(self, pkg: BackstoryPackage):
        podium = [h for h in pkg.horses if h.role in {"winner", "podium"}]
        podium_sorted = sorted(podium, key=lambda h: h.finish_position)
        names = [h.identity.name for h in podium_sorted]
        assert names[:3] == ["North Fire", "Theo", "Malleo"]
        winners = [h for h in pkg.horses if h.role == "winner"]
        assert len(winners) == 1
        assert winners[0].identity.name == "North Fire"
        assert winners[0].finish_position == 1

    def test_favorite_failed_picked(self, pkg: BackstoryPackage):
        ff = [h for h in pkg.horses if h.role == "favorite_failed"]
        assert len(ff) == 1
        assert ff[0].identity.name == "Sugar Baby"
        assert ff[0].entry.win_odds is not None and ff[0].entry.win_odds < 3.0

    def test_notable_mention_picked(self, pkg: BackstoryPackage):
        notable = [h for h in pkg.horses if h.role.startswith("notable_")]
        assert len(notable) == 1, f"genau 1 Storyline-Pferd erwartet, gefunden: {[h.role for h in notable]}"

    def test_winner_is_track_specialist(self, pkg: BackstoryPackage):
        winner = next(h for h in pkg.horses if h.role == "winner")
        assert winner.specialist.is_track_specialist is True

    def test_race_storylines(self, pkg: BackstoryPackage):
        assert "favorite_disappointed" in pkg.race_storylines

    def test_suggested_narratives_contain_track_dominance(self, pkg: BackstoryPackage):
        angles = {n.angle for n in pkg.suggested_narratives}
        assert "track_dominance" in angles

    def test_head_to_head_is_only_among_selected(self, pkg: BackstoryPackage):
        selected_ids = {h.horse_id for h in pkg.horses}
        for h in pkg.horses:
            opps = {x.opponent_horse_id for x in h.head_to_head}
            assert opps.issubset(selected_ids - {h.horse_id})

    def test_head_to_head_sugar_baby_beat_theo(self, pkg: BackstoryPackage):
        sugar = next(h for h in pkg.horses if h.identity.name == "Sugar Baby")
        h2h_theo = next(x for x in sugar.head_to_head if x.opponent_name == "Theo")
        assert h2h_theo.previous_meetings >= 1
        assert h2h_theo.wins_against >= 1
        assert h2h_theo.losses_against == 0

    def test_json_round_trip(self, pkg: BackstoryPackage):
        s = pkg.to_json()
        parsed = json.loads(s)
        assert parsed["race_meta"]["race_id"] == 2655216
        # Stelle sicher, dass nichts numpy-Typen drin sind, die json sonst zerlegt:
        # (Validierung passiert implizit via json.loads.)
        assert isinstance(parsed["horses"], list)
        assert len(parsed["horses"]) == len(pkg.horses)


@pytest.mark.skipif(not _csvs_present(), reason="data/raw/ CSVs fehlen")
def test_unknown_race_raises():
    with pytest.raises(ValueError):
        build_backstory(race_id=999_999_999, **_default_paths())
