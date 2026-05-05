"""Datenklassen für die Moment-Detection-Pipeline.

Drei Ebenen:
- Event:    Roher Detektor-Treffer (ein Lead-Change, ein Closing Run, ...).
- Moment:   Geclusterte Events nach Aggregation, mit KI-Anreicherung.
- MomentPackage: finales Output-Objekt fürs Rendering und die UI.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any, Optional

import numpy as np


@dataclass
class Event:
    """Ein einzelner Detektor-Treffer im Tracking."""

    center_seconds: float
    start_seconds: float
    end_seconds: float
    primary_type: str
    score: int
    score_breakdown: list[str] = field(default_factory=list)
    horses_involved: list[int] = field(default_factory=list)
    secondary_types: list[str] = field(default_factory=list)
    notes: str = ""


@dataclass
class InvolvedHorse:
    horse_id: int
    name: Optional[str]
    role: Optional[str]
    finish_position: Optional[int]


@dataclass
class Moment:
    """Geclustertes Event mit KI-Description."""

    clip_id: str
    start_seconds: float
    end_seconds: float
    duration_seconds: float
    primary_type: str
    secondary_types: list[str]
    score: int
    score_breakdown: list[str]
    involved_horses: list[InvolvedHorse]
    ai_description: str = ""
    ai_hook: str = ""
    ai_fallback_used: bool = False


@dataclass
class MomentPackage:
    race_id: int
    race_narrative: str
    moments: list[Moment]
    narrative_fallback_used: bool = False

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(asdict(self), indent=indent, default=_json_default, ensure_ascii=False)


def _json_default(value: Any) -> Any:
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
