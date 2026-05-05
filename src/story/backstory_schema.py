"""Datenmodell für das BackstoryPackage, das ans Video-Team geht."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any, Optional

import numpy as np


@dataclass
class RaceMeta:
    race_id: int
    title: Optional[str]
    date: Optional[str]
    track: Optional[str]
    distance_m: Optional[int]
    surface: Optional[str]
    track_condition: Optional[str]
    race_class: Optional[str]
    prize_money_eur: Optional[float]
    runner_count: Optional[int]
    official_finish_time: Optional[str]


@dataclass
class HorseIdentity:
    name: Optional[str]
    age: Optional[int]
    gender: Optional[str]
    sire: Optional[str]
    dam: Optional[str]
    trainer: Optional[str]
    owner: Optional[str]
    birth_country: Optional[str]


@dataclass
class RaceEntry:
    starting_box: Optional[int]
    starting_number: Optional[int]
    win_odds: Optional[float]
    weight_kg: Optional[float]
    rider_name: Optional[str]


@dataclass
class CareerStats:
    total_starts: int
    wins: int
    places_top3: int
    win_rate_pct: float
    place_rate_pct: float
    career_prize_money_eur: float
    first_career_start: Optional[str]
    last_win_date: Optional[str]
    days_since_last_win: Optional[int]


@dataclass
class FormResult:
    date: Optional[str]
    track: Optional[str]
    distance_m: Optional[int]
    place: Optional[int]
    field_size: Optional[int]
    odds: Optional[float]


@dataclass
class FormStats:
    last_5_results: list[FormResult]
    form_trend: str
    days_since_last_race: Optional[int]
    consecutive_top3_count: int


@dataclass
class SpecialistStats:
    this_track_starts: int
    this_track_top3: int
    this_track_wins: int
    this_distance_starts: int
    this_distance_top3: int
    is_track_specialist: bool
    is_distance_specialist: bool


@dataclass
class HeadToHead:
    opponent_name: Optional[str]
    opponent_horse_id: int
    previous_meetings: int
    wins_against: int
    losses_against: int


@dataclass
class HorsePackage:
    horse_id: int
    identity: HorseIdentity
    entry: RaceEntry
    finish_position: Optional[int]
    role: str
    career: CareerStats
    form: FormStats
    specialist: SpecialistStats
    head_to_head: list[HeadToHead]
    narrative_tags: list[str]


@dataclass
class SuggestedNarrative:
    angle: str
    headline: str
    supporting_data: list[str]


@dataclass
class BackstoryPackage:
    race_meta: RaceMeta
    horses: list[HorsePackage]
    race_storylines: list[str] = field(default_factory=list)
    suggested_narratives: list[SuggestedNarrative] = field(default_factory=list)

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(asdict(self), indent=indent, default=_json_default, ensure_ascii=False)


def _json_default(value: Any) -> Any:
    """Fallback für numpy-/pandas-Typen, damit json.dumps nicht streikt."""
    if isinstance(value, np.bool_):
        return bool(value)
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        if np.isnan(value):
            return None
        return float(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    if hasattr(value, "isoformat"):
        return value.isoformat()
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")
