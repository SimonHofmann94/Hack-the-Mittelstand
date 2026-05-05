"""Tests für den Story-Merger (Backstory + Layer-1-Events → ClipBriefing)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.story.backstory_builder import DEFAULT_RAW_DIR, _default_paths, build_backstory
from src.story.clip_briefing import _build_briefing_from_raw, build_briefing

FIXTURE = Path(__file__).parent / "fixtures" / "events_2655216.json"
REQUIRED_CSVS = ["race.csv", "runner.csv", "horse.csv", "rider.csv", "horse_performance.csv"]


def _csvs_present() -> bool:
    return all((DEFAULT_RAW_DIR / name).exists() for name in REQUIRED_CSVS)


@pytest.mark.skipif(not _csvs_present(), reason="data/raw/ CSVs fehlen — Merger-Integration übersprungen")
class TestMergerOnFixture:
    """Test gegen das Fixture events_2655216.json — happy path."""

    @pytest.fixture(scope="class")
    def briefing(self):
        backstory = build_backstory(race_id=2655216, **_default_paths())
        return build_briefing(backstory, FIXTURE, **_default_paths())

    def test_no_warnings(self, briefing):
        assert briefing.warnings == []

    def test_event_count(self, briefing):
        assert len(briefing.events) == 5

    def test_events_sorted_by_time(self, briefing):
        ts = [e.t_rel_s for e in briefing.events]
        assert ts == sorted(ts)

    def test_photo_finish_event_horses_all_in_backstory(self, briefing):
        photo = next(e for e in briefing.events if e.event_type == "photo_finish")
        assert len(photo.horses) == 3
        assert all(h.in_backstory for h in photo.horses)
        names = {h.name for h in photo.horses}
        assert names == {"North Fire", "Theo", "Malleo"}

    def test_lead_change_includes_non_backstory_horse(self, briefing):
        # Honour Whim (3756324) finished 8th — nicht im Top-3+Notable-Slice.
        # Der Merger soll ihn trotzdem mit name+odds anreichern.
        lc = next(e for e in briefing.events if e.event_type == "lead_change")
        non_backstory = [h for h in lc.horses if not h.in_backstory]
        assert len(non_backstory) == 1
        assert non_backstory[0].name == "Honour Whim"
        assert non_backstory[0].horse_id == 3756324
        assert non_backstory[0].finish_position == 8
        assert non_backstory[0].win_odds is not None

    def test_clip_window_falls_back_to_default(self, briefing):
        lc = next(e for e in briefing.events if e.event_type == "lead_change")
        # Im Fixture hat lead_change kein clip_window_s gesetzt → Default
        assert lc.clip_window_s == (-3.0, 2.0)

    def test_clip_window_passed_through_when_set(self, briefing):
        photo = next(e for e in briefing.events if e.event_type == "photo_finish")
        assert photo.clip_window_s == (-6.0, 2.0)

    def test_backstory_reachable_in_briefing(self, briefing):
        assert briefing.backstory.race_meta.race_id == 2655216
        assert any(h.identity.name == "North Fire" for h in briefing.backstory.horses)

    def test_json_serializable(self, briefing):
        s = briefing.to_json()
        parsed = json.loads(s)
        assert parsed["race_id"] == 2655216
        assert len(parsed["events"]) == 5
        assert parsed["events"][0]["event_type"] == "start_explosion"


@pytest.mark.skipif(not _csvs_present(), reason="data/raw/ CSVs fehlen")
class TestMergerWarnings:
    """Eingaben mit Defekten sollen Warnungen produzieren, aber nicht crashen."""

    @pytest.fixture(scope="class")
    def backstory(self):
        return build_backstory(race_id=2655216, **_default_paths())

    def test_race_id_mismatch(self, backstory):
        raw = {"race_id": 9999, "events": []}
        b = _build_briefing_from_raw(
            backstory, raw,
            runner_csv=DEFAULT_RAW_DIR / "runner.csv",
            horse_csv=DEFAULT_RAW_DIR / "horse.csv",
            rider_csv=DEFAULT_RAW_DIR / "rider.csv",
        )
        assert any("race_id" in w for w in b.warnings)

    def test_empty_horses_involved(self, backstory):
        raw = {
            "race_id": 2655216,
            "events": [{"t_rel_s": 10.0, "event_type": "field_bunching", "horses_involved": []}],
        }
        b = _build_briefing_from_raw(
            backstory, raw,
            runner_csv=DEFAULT_RAW_DIR / "runner.csv",
            horse_csv=DEFAULT_RAW_DIR / "horse.csv",
            rider_csv=DEFAULT_RAW_DIR / "rider.csv",
        )
        assert any("horses_involved leer" in w for w in b.warnings)
        assert len(b.events) == 1  # trotzdem durchgereicht

    def test_unknown_horse_id(self, backstory):
        raw = {
            "race_id": 2655216,
            "events": [{"t_rel_s": 10.0, "event_type": "accel_spike", "horses_involved": [12345]}],
        }
        b = _build_briefing_from_raw(
            backstory, raw,
            runner_csv=DEFAULT_RAW_DIR / "runner.csv",
            horse_csv=DEFAULT_RAW_DIR / "horse.csv",
            rider_csv=DEFAULT_RAW_DIR / "rider.csv",
        )
        assert any("12345" in w for w in b.warnings)
        # Event bleibt drin, aber ohne Pferde-Refs
        assert b.events[0].horses == []

    def test_non_ascending_times_warns(self, backstory):
        raw = {
            "race_id": 2655216,
            "events": [
                {"t_rel_s": 50.0, "event_type": "lead_change", "horses_involved": [3486086]},
                {"t_rel_s": 30.0, "event_type": "accel_spike", "horses_involved": [2938058]},
            ],
        }
        b = _build_briefing_from_raw(
            backstory, raw,
            runner_csv=DEFAULT_RAW_DIR / "runner.csv",
            horse_csv=DEFAULT_RAW_DIR / "horse.csv",
            rider_csv=DEFAULT_RAW_DIR / "rider.csv",
        )
        assert any("nicht aufsteigend" in w for w in b.warnings)
