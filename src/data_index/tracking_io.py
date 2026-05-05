"""Tracking-JSONL Loader und ID-Mapping.

Tracking-Format pro Zeile (newline-delimited JSON):
    {"T": "2026-04-19T09:02:07.0Z", "I": "MU20260419110002",
     "X": 11.6748059, "Y": 48.1493839, "V": 0.40, "P": 2200.0, "SF": null}

Tracking-ID-Encoding: <BAHN><JJJJMMTT><HHMM><PROGNR>
    z.B. MU 20260419 1100 02 → München, 19.04.2026, post-time 11:00, prognr 02
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


@dataclass(frozen=True)
class TrackingSample:
    t: datetime          # UTC, mit timezone
    horse_id_track: str  # raw tracking-ID, z.B. 'MU20260419110002'
    x: float             # GPS-Längengrad
    y: float             # GPS-Breitengrad
    v: float             # m/s
    p: float             # Distanz zum Ziel in Metern (positiv = vor Ziel, 0 = überquert)
    sf: float | None     # Schrittfrequenz Hz, oft None


def load_tracking(path: Path | str) -> list[TrackingSample]:
    """Lädt JSONL → Liste TrackingSample, sortiert nach Zeit."""
    path = Path(path)
    samples: list[TrackingSample] = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            d = json.loads(line)
            samples.append(
                TrackingSample(
                    t=datetime.fromisoformat(d["T"].replace("Z", "+00:00")),
                    horse_id_track=d["I"],
                    x=float(d["X"]),
                    y=float(d["Y"]),
                    v=float(d["V"]),
                    p=float(d["P"]),
                    sf=float(d["SF"]) if d.get("SF") is not None else None,
                )
            )
    samples.sort(key=lambda s: s.t)
    return samples


def prognr_from_tracking_id(tracking_id: str) -> int:
    """Letzte 2 Stellen der Tracking-ID = prognr.

    'MU20260419110002' → 2
    """
    return int(tracking_id[-2:])


def group_by_horse(samples: list[TrackingSample]) -> dict[str, list[TrackingSample]]:
    """Tracking-ID → chronologisch sortierte Sample-Liste."""
    out: dict[str, list[TrackingSample]] = {}
    for s in samples:
        out.setdefault(s.horse_id_track, []).append(s)
    for seq in out.values():
        seq.sort(key=lambda s: s.t)
    return out
