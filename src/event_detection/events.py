"""Event-Schema, das von Layer 1 nach Layer 2 wandert."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

EventType = Literal[
    "start_explosion",
    "lead_change",
    "gap_close",
    "accel_spike",
    "final_chase",
    "photo_finish",
    "audio_peak",
    "odds_volatility",
]


class Event(BaseModel):
    timestamp: float = Field(description="Sekunden seit Rennstart")
    event_type: EventType
    intensity: float = Field(ge=0, le=1, description="0..1 normalisiert")
    horses_involved: list[str] = Field(default_factory=list)
    notes: str = ""
