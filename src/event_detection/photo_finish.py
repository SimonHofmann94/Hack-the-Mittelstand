"""Photo-Finish-Detector — Sieg-Foto-Finish, Hybrid aus Tracking + Renndaten.

Triggert nur wenn BEIDE Signale stimmen:
  1. Tracking-Δt(Platz 1 → Platz 2) < THRESHOLD_S
  2. finishtext bei Platz 2 ∈ FINISHTEXT_KEYWORDS (Richter-Urteil)

So fangen wir Tracking-Anomalien (z.B. MUN R4: 0.043s Tracking, aber
finishtext '2½ Längen') heraus und liefern nur Photo-Finishes, die der
offizielle Renn-Richter auch als knapp eingestuft hat.

Output ist Schema-konform — siehe docs/events_schema.md.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from src.data_index.races import Race
from src.data_index.tracking_io import TrackingSample, group_by_horse, prognr_from_tracking_id

THRESHOLD_S = 0.15  # ~1 Pferdelänge bei Galopp 16 m/s
FINISHTEXT_KEYWORDS = {"nk", "kopf", "kurzer kopf"}  # case-insensitive match
START_V_THRESHOLD = 3.0
START_FIELD_FRACTION = 0.5


def race_start_time(samples: list[TrackingSample]) -> datetime:
    """Erstes Sample, bei dem ≥50% des Feldes V > 3 m/s hat = Boxen geöffnet."""
    by_t: dict[datetime, list[TrackingSample]] = {}
    for s in samples:
        by_t.setdefault(s.t, []).append(s)
    for t in sorted(by_t):
        field_at_t = by_t[t]
        moving = sum(1 for s in field_at_t if s.v > START_V_THRESHOLD)
        if field_at_t and moving / len(field_at_t) >= START_FIELD_FRACTION:
            return t
    return samples[0].t  # fallback


def finish_crossing_time(seq: list[TrackingSample]) -> float | None:
    """Sub-Sekunden-Zielzeit: t(letztes P>0) + P/V (Sekunden bis P=0).

    Liefert UTC-Sekunden (timestamp). None wenn das Pferd das Ziel nie erreicht.
    """
    last_pos: TrackingSample | None = None
    for s in seq:
        if s.p > 0:
            last_pos = s
    if last_pos is None or last_pos.v <= 0:
        return None
    return last_pos.t.timestamp() + last_pos.p / last_pos.v


def detect(race: Race, samples: list[TrackingSample]) -> dict[str, Any] | None:
    """Returns Event-Dict wenn Sieg-Foto-Finish, sonst None.

    Sieg-Foto-Finish (Option A): gap(Platz 1 → Platz 2) < THRESHOLD_S.
    horses_involved: Top 3 (Sieger zuerst), aus runner.csv finish_order.
    """
    by_horse_track = group_by_horse(samples)

    crossings: list[tuple[float, str]] = []
    for tid, seq in by_horse_track.items():
        tc = finish_crossing_time(seq)
        if tc is not None:
            crossings.append((tc, tid))
    if len(crossings) < 2:
        return None
    crossings.sort()

    t_finish_winner = crossings[0][0]
    t_finish_second = crossings[1][0]
    gap_1_2 = t_finish_second - t_finish_winner

    if gap_1_2 >= THRESHOLD_S:
        return None  # Kein Tracking-knappes Finish

    p2_runner = next((r for r in race.runners if r.finish_order == 2), None)
    if p2_runner is None:
        return None
    if p2_runner.finish_text.strip().lower() not in FINISHTEXT_KEYWORDS:
        return None  # Tracking sagt knapp, aber Richter sagt nein → keine PF

    intensity = max(0.0, 1.0 - gap_1_2 / THRESHOLD_S)

    podium = [r for r in race.runners if r.finish_order in (1, 2, 3)]
    podium.sort(key=lambda r: r.finish_order or 999)
    horses_involved = [r.horse_id for r in podium]

    podium_gaps_s: dict[str, float] = {}
    if len(crossings) >= 3:
        gap_2_3 = crossings[2][0] - crossings[1][0]
        podium_gaps_s = {
            "1_to_2": round(gap_1_2, 3),
            "2_to_3": round(gap_2_3, 3),
        }
    else:
        podium_gaps_s = {"1_to_2": round(gap_1_2, 3)}

    leaders = [
        race.runner_by_prognr(prognr_from_tracking_id(crossings[i][1])).horse_id
        for i in (0, 1)
        if race.runner_by_prognr(prognr_from_tracking_id(crossings[i][1])) is not None
    ]

    t_start = race_start_time(samples)
    t_rel_s = round(t_finish_winner - t_start.timestamp(), 2)
    t_iso = datetime.fromtimestamp(t_finish_winner, tz=t_start.tzinfo).isoformat()

    return {
        "t_rel_s": t_rel_s,
        "t_iso": t_iso,
        "event_type": "photo_finish",
        "intensity": round(intensity, 3),
        "horses_involved": horses_involved,
        "details": {
            "min_gap_s": round(gap_1_2, 3),
            "podium_gaps_s": podium_gaps_s,
            "leaders": leaders,
        },
    }
