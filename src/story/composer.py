"""Story-Composer: aus Events + horse_performance baut Claude den Bogen."""
from __future__ import annotations

import os
from typing import Literal

from anthropic import Anthropic
from pydantic import BaseModel, Field

from src.event_detection.events import Event

StoryType = Literal[
    "underdog_win",
    "favorite_failure",
    "photo_finish",
    "comeback",
    "wire_to_wire",
    "tactical_surprise",
]


class KeyMoment(BaseModel):
    timestamp: float
    description: str
    importance: float = Field(ge=0, le=1)


class Story(BaseModel):
    type: StoryType
    protagonist: str = Field(description="Pferd-ID oder Reiter-Name")
    arc: str = Field(description="2–3 Sätze, was die Geschichte erzählt")
    key_moments: list[KeyMoment]
    context_facts: list[str] = Field(
        default_factory=list,
        description="Aus Stammdaten: 'gewann letztes Jahr in Köln', 'Quote 23:1' etc.",
    )


def compose_story(
    events: list[Event],
    race_metadata: dict,
    horse_history: dict[str, list[dict]],
    *,
    model: str | None = None,
) -> Story:
    """Bittet Claude, aus Events + Kontext die beste Story zu wählen.

    TODO Person C:
        - System-Prompt mit Story-Typen + few-shot examples
        - Tool-use für strukturierten Story-Output (oder JSON-Mode)
        - Auswahl-Heuristik bei mehreren Story-Kandidaten
    """
    client = Anthropic()
    model = model or os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-4-6")
    raise NotImplementedError("Story composition — Person C")
