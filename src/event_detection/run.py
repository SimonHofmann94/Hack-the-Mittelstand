"""Orchestrator: detektiert Events für alle Rennen, schreibt data/events/<race_id>.json.

Aufruf:
    python -m src.event_detection.run            # alle 14 Rennen
    python -m src.event_detection.run 2652576    # einzelnes Rennen
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from src.data_index import (
    Race,
    files,
    load_races,
    load_tracking,
)
from src.data_index.tracking_io import TrackingSample, group_by_horse
from src.event_detection import photo_finish

EVENTS_DIR = Path(__file__).resolve().parents[2] / "data" / "events"


def build_event_doc(race: Race, samples: list[TrackingSample]) -> dict:
    """Baut das Top-Level-Doc gemäß docs/events_schema.md."""
    events: list[dict] = []
    pf = photo_finish.detect(race, samples)
    if pf is not None:
        events.append(pf)

    events.sort(key=lambda e: e["t_rel_s"])
    t_start = photo_finish.race_start_time(samples)
    return {
        "race_id": race.race_id,
        "race_start_iso": t_start.isoformat(),
        "video_start_iso": None,
        "events": events,
    }


def process_race(race: Race) -> dict | None:
    try:
        path = files.tracking_path(race)
    except FileNotFoundError:
        print(f"  ⚠ {race.race_id}: Tracking fehlt — übersprungen", file=sys.stderr)
        return None
    samples = load_tracking(path)
    doc = build_event_doc(race, samples)
    out = EVENTS_DIR / f"{race.race_id}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return doc


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("race_id", nargs="?", type=int, help="Einzelnes Rennen")
    args = parser.parse_args()

    races = load_races()
    if args.race_id is not None:
        races = [r for r in races if r.race_id == args.race_id]
        if not races:
            print(f"Race {args.race_id} unbekannt.", file=sys.stderr)
            return 1

    print(f"Verarbeite {len(races)} Rennen → {EVENTS_DIR}/")
    pf_count = 0
    for race in races:
        doc = process_race(race)
        if doc is None:
            continue
        pf_events = [e for e in doc["events"] if e["event_type"] == "photo_finish"]
        marker = "⭐" if pf_events else "  "
        n_horses = len({s.horse_id_track for s in load_tracking(files.tracking_path(race))})
        print(f"  {marker} {race.race_id}  {race.track_code} R{race.number}  "
              f"{race.title[:55]:<55}  events={len(doc['events'])}  horses={n_horses}")
        if pf_events:
            pf_count += 1
            e = pf_events[0]
            print(f"       → photo_finish: gap={e['details']['min_gap_s']}s "
                  f"intensity={e['intensity']} horses={e['horses_involved']}")

    print(f"\nPhoto-Finishes gefunden: {pf_count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
