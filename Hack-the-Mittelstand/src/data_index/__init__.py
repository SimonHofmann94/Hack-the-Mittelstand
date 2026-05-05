"""Daten-Index: lädt Renndaten und Tracking, mappt zwischen den ID-Schemas.

Single source of truth für:
- Race + Runner aus CSVs (29.04 snapshot — deckt beide Renntage)
- Tracking JSONL pro Rennen
- Tracking-ID (z.B. 'MU20260419110002') ↔ runner.prognr ↔ runner.horse_id
- Bahncode (MUN/DUS) ↔ Bahnname (München/Düsseldorf)
"""
from src.data_index.races import Race, Runner, get_race, load_races
from src.data_index.tracking_io import TrackingSample, load_tracking, prognr_from_tracking_id
from src.data_index.files import tracking_path, video_path

__all__ = [
    "Race",
    "Runner",
    "TrackingSample",
    "load_races",
    "get_race",
    "load_tracking",
    "tracking_path",
    "video_path",
    "prognr_from_tracking_id",
]
