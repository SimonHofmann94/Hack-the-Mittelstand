"""Story-Merger: Backstory + Layer-1-Events → ClipBriefing fürs Video-Team.

Nutzung als Bibliothek:
    from src.story.backstory_builder import build_backstory, _default_paths
    from src.story.clip_briefing import build_briefing

    backstory = build_backstory(race_id=2655216, **_default_paths())
    briefing  = build_briefing(backstory, events_path, **_default_paths())
    print(briefing.to_json())

Nutzung als CLI:
    python -m src.story.clip_briefing <race_id>
        liest data/events/<race_id>.json und schreibt das Briefing nach STDOUT.
"""

from __future__ import annotations

import json
import logging
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Optional

import pandas as pd

from src.story.backstory_builder import (
    DEFAULT_RAW_DIR,
    _default_paths,
    _str_or_none,
    _to_float,
    _to_int,
    build_backstory,
)
from src.story.backstory_schema import BackstoryPackage, _json_default

log = logging.getLogger(__name__)

DEFAULT_CLIP_WINDOW_S = (-3.0, 2.0)
DEFAULT_EVENTS_DIR = Path(__file__).resolve().parents[2] / "data" / "events"


# ---------------------------------------------------------------------------
# Schema (siehe docs/events_schema.md für die Eingabe-Form)
# ---------------------------------------------------------------------------

@dataclass
class HorseRef:
    horse_id: int
    name: Optional[str]
    finish_position: Optional[int]
    win_odds: Optional[float]
    rider_name: Optional[str]
    in_backstory: bool


@dataclass
class EnrichedEvent:
    t_rel_s: float
    t_iso: Optional[str]
    event_type: str
    intensity: Optional[float]
    horses: list[HorseRef]
    clip_window_s: tuple[float, float]
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class ClipBriefing:
    race_id: int
    race_start_iso: Optional[str]
    video_start_iso: Optional[str]
    backstory: BackstoryPackage
    events: list[EnrichedEvent]
    warnings: list[str] = field(default_factory=list)

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(asdict(self), indent=indent, default=_json_default, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Runner-Index für Pferde, die nicht im Top-3+Notable-Slice sind
# ---------------------------------------------------------------------------

def _build_runner_index(
    race_id: int,
    runner_csv: Path,
    horse_csv: Path,
    rider_csv: Path,
) -> dict[int, HorseRef]:
    runner = pd.read_csv(runner_csv, sep=";")
    horse = pd.read_csv(horse_csv, sep=";").set_index("id")
    rider = pd.read_csv(rider_csv, sep=";").set_index("id")
    sub = runner[runner["race_id"] == race_id]
    out: dict[int, HorseRef] = {}
    for _, row in sub.iterrows():
        hid = int(row["horse_id"])
        try:
            h = horse.loc[hid]
        except KeyError:
            h = None
        rider_id = _to_int(row.get("rider_id"))
        try:
            r = rider.loc[rider_id] if rider_id is not None else None
        except KeyError:
            r = None
        odd = _to_float(row.get("winodd"))
        out[hid] = HorseRef(
            horse_id=hid,
            name=_str_or_none(h, "name"),
            finish_position=_to_int(row.get("finishorder")),
            win_odds=round(odd / 100, 2) if odd is not None else None,
            rider_name=_str_or_none(r, "name"),
            in_backstory=False,
        )
    return out


# ---------------------------------------------------------------------------
# Merge
# ---------------------------------------------------------------------------

def build_briefing(
    backstory: BackstoryPackage,
    events_path: Path,
    *,
    runner_csv: Path,
    horse_csv: Path,
    rider_csv: Path,
    **_unused: Any,
) -> ClipBriefing:
    """Verheirate Backstory mit Events. _unused schluckt überschüssige Pfade aus _default_paths()."""
    raw = json.loads(Path(events_path).read_text(encoding="utf-8"))
    return _build_briefing_from_raw(backstory, raw, runner_csv, horse_csv, rider_csv)


def _build_briefing_from_raw(
    backstory: BackstoryPackage,
    raw: dict,
    runner_csv: Path,
    horse_csv: Path,
    rider_csv: Path,
) -> ClipBriefing:
    warnings: list[str] = []

    if raw.get("race_id") != backstory.race_meta.race_id:
        warnings.append(
            f"events.race_id={raw.get('race_id')} != backstory.race_id={backstory.race_meta.race_id}"
        )

    runner_index = _build_runner_index(
        backstory.race_meta.race_id, runner_csv, horse_csv, rider_csv
    )

    backstory_horse_ids = {h.horse_id for h in backstory.horses}
    backstory_lookup = {h.horse_id: h for h in backstory.horses}

    enriched: list[EnrichedEvent] = []
    last_t = float("-inf")
    for idx, ev in enumerate(raw.get("events", [])):
        t_rel = _to_float(ev.get("t_rel_s"))
        if t_rel is None:
            warnings.append(f"event[{idx}]: t_rel_s fehlt, überspringe")
            continue
        if t_rel < last_t:
            warnings.append(f"event[{idx}]: t_rel_s={t_rel} nicht aufsteigend (vorher {last_t})")
        last_t = t_rel

        horses_in = ev.get("horses_involved") or []
        if not horses_in:
            warnings.append(f"event[{idx}] @t={t_rel}: horses_involved leer — Layer 3 kann nichts daraus machen")

        refs: list[HorseRef] = []
        for hid in horses_in:
            try:
                hid_int = int(hid)
            except (TypeError, ValueError):
                warnings.append(f"event[{idx}]: ungültige horse_id {hid!r}")
                continue
            if hid_int in backstory_horse_ids:
                pkg = backstory_lookup[hid_int]
                refs.append(HorseRef(
                    horse_id=hid_int,
                    name=pkg.identity.name,
                    finish_position=pkg.finish_position,
                    win_odds=pkg.entry.win_odds,
                    rider_name=pkg.entry.rider_name,
                    in_backstory=True,
                ))
            elif hid_int in runner_index:
                refs.append(runner_index[hid_int])
            else:
                warnings.append(f"event[{idx}]: horse_id={hid_int} nicht in runner.csv für race {backstory.race_meta.race_id}")

        clip_window = ev.get("clip_window_s") or list(DEFAULT_CLIP_WINDOW_S)
        try:
            clip_tuple = (float(clip_window[0]), float(clip_window[1]))
        except (TypeError, ValueError, IndexError):
            warnings.append(f"event[{idx}]: clip_window_s ungültig, nutze Default")
            clip_tuple = DEFAULT_CLIP_WINDOW_S

        enriched.append(EnrichedEvent(
            t_rel_s=t_rel,
            t_iso=ev.get("t_iso") if isinstance(ev.get("t_iso"), str) else None,
            event_type=str(ev.get("event_type") or "unknown"),
            intensity=_to_float(ev.get("intensity")),
            horses=refs,
            clip_window_s=clip_tuple,
            details=ev.get("details") or {},
        ))

    return ClipBriefing(
        race_id=backstory.race_meta.race_id,
        race_start_iso=raw.get("race_start_iso") if isinstance(raw.get("race_start_iso"), str) else None,
        video_start_iso=raw.get("video_start_iso") if isinstance(raw.get("video_start_iso"), str) else None,
        backstory=backstory,
        events=enriched,
        warnings=warnings,
    )


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _cli(argv: list[str]) -> int:
    if len(argv) < 2:
        print("usage: clip_briefing.py <race_id> [events.json]", file=sys.stderr)
        return 2
    race_id = int(argv[1])
    events_path = Path(argv[2]) if len(argv) >= 3 else DEFAULT_EVENTS_DIR / f"{race_id}.json"
    if not events_path.exists():
        print(f"events file not found: {events_path}", file=sys.stderr)
        return 1
    paths = _default_paths()
    backstory = build_backstory(race_id=race_id, **paths)
    briefing = build_briefing(backstory, events_path, **paths)
    print(briefing.to_json())
    if briefing.warnings:
        print("\n# warnings:", file=sys.stderr)
        for w in briefing.warnings:
            print(f"  - {w}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli(sys.argv))
