"""Tests für den Photo-Finish-Detector.

Erwartet einen Symlink data/raw → Daten (siehe data/README.md).
Wenn Tracking-Daten fehlen, werden Tests automatisch geskipped.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from src.data_index import files, load_races, load_tracking
from src.event_detection import photo_finish

DATA_AVAILABLE = (Path(__file__).resolve().parents[1] / "data" / "raw").exists()
pytestmark = pytest.mark.skipif(not DATA_AVAILABLE, reason="data/raw symlink fehlt")

MUNICH_R1_RACE_ID = 2652576
WINNER_HORSE_ID = 3717205
RUNNER_UP_HORSE_ID = 12740


def test_data_index_loads_14_races():
    races = load_races()
    assert len(races) == 14
    munich_dates = sum(1 for r in races if r.track_code == "MUN")
    dus_dates = sum(1 for r in races if r.track_code == "DUS")
    assert munich_dates == 7
    assert dus_dates == 7


def test_munich_r1_metadata():
    races = [r for r in load_races() if r.race_id == MUNICH_R1_RACE_ID]
    assert len(races) == 1
    race = races[0]
    assert race.track_code == "MUN"
    assert race.number == 1
    assert "Riemer Saisoneröffnung" in race.title
    assert race.winner is not None
    assert race.winner.horse_id == WINNER_HORSE_ID
    assert race.winner.prognr == 2


def test_prognr_horse_id_consistency_via_tracking():
    """Sieger im Tracking (kleinstes min(P) bzw. erste Crossing-Zeit) muss prognr-mäßig
    dem finish_order=1 in runner.csv entsprechen — über alle 14 Rennen."""
    failures = []
    for race in load_races():
        try:
            samples = load_tracking(files.tracking_path(race))
        except FileNotFoundError:
            continue
        from src.data_index.tracking_io import group_by_horse, prognr_from_tracking_id
        crossings = []
        for tid, seq in group_by_horse(samples).items():
            tc = photo_finish.finish_crossing_time(seq)
            if tc is not None:
                crossings.append((tc, prognr_from_tracking_id(tid)))
        crossings.sort()
        if not crossings:
            continue
        tracking_winner_prognr = crossings[0][1]
        csv_winner = race.winner
        if csv_winner is None:
            continue
        if csv_winner.prognr != tracking_winner_prognr:
            failures.append(
                f"race {race.race_id}: tracking-Sieger prognr={tracking_winner_prognr}, "
                f"CSV-Sieger prognr={csv_winner.prognr}"
            )
    assert not failures, "prognr↔horse_id Hypothese widerlegt: " + "; ".join(failures)


def test_munich_r1_is_photo_finish():
    race = next(r for r in load_races() if r.race_id == MUNICH_R1_RACE_ID)
    samples = load_tracking(files.tracking_path(race))
    event = photo_finish.detect(race, samples)
    assert event is not None
    assert event["event_type"] == "photo_finish"
    assert 0.05 < event["details"]["min_gap_s"] < 0.10
    assert 0.4 < event["intensity"] < 0.6
    assert event["horses_involved"][0] == WINNER_HORSE_ID
    assert event["horses_involved"][1] == RUNNER_UP_HORSE_ID
    assert WINNER_HORSE_ID in event["details"]["leaders"]
    assert RUNNER_UP_HORSE_ID in event["details"]["leaders"]


def test_only_one_photo_finish_in_dataset():
    """Sanity-Check: nur ein einziges Sieg-Foto-Finish nach enger Definition."""
    pf_count = 0
    pf_race_ids = []
    for race in load_races():
        try:
            samples = load_tracking(files.tracking_path(race))
        except FileNotFoundError:
            continue
        if photo_finish.detect(race, samples) is not None:
            pf_count += 1
            pf_race_ids.append(race.race_id)
    assert pf_count == 1, f"Erwartet: 1 Photo-Finish; gefunden: {pf_race_ids}"
    assert pf_race_ids == [MUNICH_R1_RACE_ID]
