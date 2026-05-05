"""Moment-Detection-Pipeline für Pferderennen-Tracking.

Drei Phasen + KI-Anreicherung:

    Phase 1 — Daten laden, Race-Start finden, rank/race_phase pro Zeit
    Phase 2 — Detektoren: start, pass, closing_run, finish
    Phase 3 — Cluster/Aggregation/Top-N
    Phase 4 — Gemini-Anreicherung (in ai_enrichment.py)

CLI:
    python -m src.moment_detection.moment_detector \\
        <tracking_jsonl> <backstory_json> <race_id>
"""
from __future__ import annotations

import itertools
import json
import os
import sys
from pathlib import Path
from typing import Iterable, Optional

import numpy as np
import pandas as pd

from src.moment_detection.moment_schema import (
    Event,
    InvolvedHorse,
    Moment,
    MomentPackage,
)

# ---------------------------------------------------------------------------
# Konstanten
# ---------------------------------------------------------------------------

RACE_START_SPEED_MS = 2.0           # m/s
RACE_START_FRACTION = 0.75          # 75% der Pferde müssen bewegen
PASS_HYSTERESIS_SAMPLES = 2         # bei 1 Hz = 2 Sekunden
PASS_WINDOW = 4.0                   # ± 4s um den Pass-Zeitpunkt
PASS_BUNDLE_S = 1.5                 # mehrere Paar-Pässe innerhalb dieses Fensters = 1 Event
MAX_CLIP_DURATION_S = 14.0          # harte Obergrenze für non-anchor Clips
CLOSING_LATE_DISTANCE_M = 600.0
CLOSING_LATE_FALLBACK_S = 60.0
CLOSING_MIN_PLACES = 3
START_PRE_S = 3.0
START_POST_S = 8.0
FINISH_PRE_S = 8.0
FINISH_POST_S = 2.0
CLUSTER_GAP_S = 2.0
PRE_ROLL_S = 3.0
POST_ROLL_S = 3.0
MIN_CLUSTER_SCORE = 25
MAX_MOMENTS = 6


# ---------------------------------------------------------------------------
# Phase 1 — Daten laden und vorbereiten
# ---------------------------------------------------------------------------

def load_tracking_jsonl(path: Path) -> pd.DataFrame:
    """Liest .points.ashx.json (echte JSONL, eine Zeile pro Sample)."""
    rows: list[dict] = []
    with Path(path).open() as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rows.append(json.loads(line))
    if not rows:
        raise ValueError(f"Tracking-File {path} ist leer")
    df = pd.DataFrame(rows)
    df["T"] = pd.to_datetime(df["T"], utc=True)
    df = df.sort_values(["T", "I"]).reset_index(drop=True)
    return df


def detect_race_start(df: pd.DataFrame) -> pd.Timestamp:
    """Erster Zeitstempel, an dem >=75% der Pferde V > 2 m/s haben."""
    grouped = df.groupby("T")
    horse_count = df["I"].nunique()
    threshold = max(1, int(np.ceil(RACE_START_FRACTION * horse_count)))
    moving = grouped.apply(lambda g: int((g["V"] > RACE_START_SPEED_MS).sum()))
    moving = moving[moving >= threshold]
    if moving.empty:
        # Fallback: nimm den ersten Zeitstempel mit irgendeiner Bewegung
        any_moving = grouped.apply(lambda g: int((g["V"] > RACE_START_SPEED_MS).any()))
        any_moving = any_moving[any_moving > 0]
        if any_moving.empty:
            return df["T"].min()
        return any_moving.index[0]
    return moving.index[0]


def prepare_race_frame(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.Timestamp, float]:
    """Schneidet Box-Phase ab, normiert race_seconds, fügt rank + race_phase ein.

    Liefert: (race_df, race_start_T, start_distance_m).
    Race-Frame enthält 3 Sekunden Pre-Race (Boxen-Phase), damit der Start-Detektor
    den Boxen-Anteil noch sieht.
    """
    race_start_T = detect_race_start(df)
    pre_race_cutoff = race_start_T - pd.Timedelta(seconds=START_PRE_S)
    race_df = df[df["T"] >= pre_race_cutoff].copy()
    race_df["race_seconds"] = (race_df["T"] - race_start_T).dt.total_seconds()

    race_df["rank"] = race_df.groupby("T")["P"].rank(method="min", ascending=True).astype(int)

    in_race = race_df[race_df["race_seconds"] >= 0]
    start_distance = float(in_race["P"].max()) if not in_race.empty else float(race_df["P"].max())

    leader_p = race_df.groupby("race_seconds")["P"].min()
    early_threshold = 0.66 * start_distance
    late_threshold = 0.33 * start_distance

    def _phase_for_p(p: float) -> str:
        if p > early_threshold:
            return "early"
        if p < late_threshold:
            return "late"
        return "middle"

    race_phase_lookup = {t: _phase_for_p(p) for t, p in leader_p.items()}
    race_df["race_phase"] = race_df["race_seconds"].map(race_phase_lookup).fillna("early")
    return race_df, race_start_T, start_distance


# ---------------------------------------------------------------------------
# Phase 2 — Detektoren
# ---------------------------------------------------------------------------

def _horse_ids(race_df: pd.DataFrame) -> list[str]:
    return sorted(race_df["I"].unique().tolist())


def _interpolate_finish_time(times: np.ndarray, ps: np.ndarray) -> Optional[float]:
    """Sub-Sekunden-Interpolation: P fällt zwischen zwei Samples auf 0.

    Liefert die geschätzte Zeit der Ziellinie (race_seconds) oder None.
    """
    if len(times) < 2:
        return None
    # Suche letzten Index mit P > 0, gefolgt von P <= 0
    pos = np.where(ps > 0)[0]
    if len(pos) == 0:
        return float(times[0])
    last_pos = int(pos[-1])
    if last_pos + 1 >= len(times):
        return None  # nie unter 0 gefallen
    p_before = float(ps[last_pos])
    p_after = float(ps[last_pos + 1])
    t_before = float(times[last_pos])
    t_after = float(times[last_pos + 1])
    if p_before <= 0:
        return t_before
    span_p = p_before - p_after
    if span_p <= 0:
        return t_after
    frac = p_before / span_p
    return t_before + frac * (t_after - t_before)


def compute_finish_order(
    race_df: pd.DataFrame,
    horse_lookup: Optional[dict[int, dict]] = None,
) -> dict[str, int]:
    """Liefert {horse_id: finish_position}.

    Quellen-Hierarchie:
    1. Wenn horse_lookup gegeben und Backstory finish_position kennt → nutzen.
    2. Sonst Tracking-basiert, mit Sub-Sekunden-P-Interpolation.
    3. Tie-Break bei gleicher interpolierter Zeit: rank method='min'.
    DNFs (kein P<=0) bekommen Plätze hinten.
    """
    horse_ids = _horse_ids(race_df)

    # Backstory-basiert über starting_number
    backstory_positions: dict[str, int] = {}
    if horse_lookup:
        for hid in horse_ids:
            num = _starting_number_from_tracking_id(hid)
            if num is None:
                continue
            meta = horse_lookup.get(num)
            if meta and meta.get("finish_position") is not None:
                backstory_positions[hid] = int(meta["finish_position"])

    # Tracking-basiert mit Interpolation als Fallback
    in_race = race_df[race_df["race_seconds"] >= 0].sort_values(["I", "race_seconds"])
    interp_times: dict[str, float] = {}
    for hid, group in in_race.groupby("I"):
        t_arr = group["race_seconds"].to_numpy()
        p_arr = group["P"].to_numpy()
        t_finish = _interpolate_finish_time(t_arr, p_arr)
        if t_finish is not None:
            interp_times[hid] = t_finish

    # Backstory belegt feste Plätze. Pferde ohne Backstory bekommen die
    # restlichen freien Plätze in der Reihenfolge ihrer Tracking-Finish-Zeit.
    final: dict[str, int] = dict(backstory_positions)
    used_positions = set(final.values())
    unknown_hids = [hid for hid in horse_ids if hid not in final]
    unknown_hids.sort(key=lambda h: interp_times.get(h, 1e9))

    available: list[int] = []
    p = 1
    while len(available) < len(unknown_hids):
        if p not in used_positions:
            available.append(p)
        p += 1

    for i, hid in enumerate(unknown_hids):
        final[hid] = available[i]
    return final


def _starting_number_from_tracking_id(tracking_id: str) -> Optional[int]:
    """Letzte 2 Ziffern der Tracking-ID = Startnummer."""
    if not isinstance(tracking_id, str) or len(tracking_id) < 2:
        return None
    suffix = tracking_id[-2:]
    if not suffix.isdigit():
        return None
    return int(suffix)


def detect_start_event(race_df: pd.DataFrame) -> Event:
    """Immer-drin Start-Moment: 3s vor Race-Start bis 8s nach Race-Start."""
    horse_ids = _horse_ids(race_df)
    return Event(
        center_seconds=0.0,
        start_seconds=-START_PRE_S,
        end_seconds=START_POST_S,
        primary_type="start",
        score=45,
        score_breakdown=["Race-Start: Boxen + Antritt"],
        horses_involved=[_starting_number_from_tracking_id(h) for h in horse_ids if _starting_number_from_tracking_id(h) is not None],
        notes="Immer-drin Start-Cluster",
    )


def detect_pass_events(
    race_df: pd.DataFrame,
    horse_lookup: Optional[dict[int, dict]] = None,
) -> list[Event]:
    """Findet Rangwechsel mit 2s-Hysterese. Pässe innerhalb PASS_BUNDLE_S werden zu einem Event verschmolzen.

    Pässe werden nur über die rennaktive Phase (P>0) gesucht: nach Zielüberquerung
    sind Ränge unzuverlässig (alle bei P=0 tied).
    """
    in_race = race_df[(race_df["race_seconds"] >= 0) & (race_df["P"] > 0)]
    if in_race.empty:
        return []

    pivot = in_race.pivot_table(
        index="race_seconds", columns="I", values="rank", aggfunc="first"
    ).sort_index()

    times = pivot.index.to_numpy()
    horse_ids = sorted(pivot.columns.tolist())

    last_idx = len(times) - 1
    finish_order = compute_finish_order(race_df, horse_lookup)

    leader_p = in_race.groupby("race_seconds")["P"].min()
    start_distance = race_df["P"].max()
    late_threshold = 0.33 * start_distance

    # Erste Schleife: alle Paar-Pässe sammeln
    raw_passes: list[dict] = []  # {t_pass, a, b}
    for a, b in itertools.combinations(horse_ids, 2):
        series_a = pivot[a].to_numpy()
        series_b = pivot[b].to_numpy()
        valid = ~(np.isnan(series_a) | np.isnan(series_b))
        if valid.sum() < PASS_HYSTERESIS_SAMPLES + 2:
            continue

        diff = series_a - series_b
        sign = np.sign(diff)

        for i in range(1, last_idx):
            if not valid[i] or not valid[i - 1]:
                continue
            if sign[i] == sign[i - 1] or sign[i] == 0:
                continue
            future_end = min(last_idx + 1, i + PASS_HYSTERESIS_SAMPLES + 1)
            future = sign[i:future_end]
            if len(future) < PASS_HYSTERESIS_SAMPLES:
                continue
            if not np.all(future == sign[i]):
                continue
            raw_passes.append({"t_pass": float(times[i]), "a": a, "b": b})

    if not raw_passes:
        return []

    # Pässe nach Zeit sortieren und in Buckets innerhalb PASS_BUNDLE_S gruppieren
    raw_passes.sort(key=lambda p: p["t_pass"])
    buckets: list[list[dict]] = []
    for p in raw_passes:
        if buckets and (p["t_pass"] - buckets[-1][-1]["t_pass"]) <= PASS_BUNDLE_S:
            buckets[-1].append(p)
        else:
            buckets.append([p])

    events: list[Event] = []
    for bucket in buckets:
        # Center = Mittelwert der Pass-Zeitpunkte
        t_center = float(np.mean([p["t_pass"] for p in bucket]))

        # Pässe in den ersten Sekunden gehören zum Start-Chaos und werden bereits
        # vom Start-Event abgedeckt — überspringen.
        if t_center < START_POST_S:
            continue

        try:
            phase_p = float(leader_p.loc[round(t_center)])
        except KeyError:
            phase_p = float(leader_p.iloc[(np.abs(leader_p.index - t_center)).argmin()])
        is_late = phase_p < late_threshold

        # Beteiligte Pferde
        horses_in_bucket: set[str] = set()
        for p in bucket:
            horses_in_bucket.add(p["a"])
            horses_in_bucket.add(p["b"])

        any_top3_pair = any(
            finish_order.get(p["a"], 99) <= 3 and finish_order.get(p["b"], 99) <= 3
            for p in bucket
        )

        score = 30
        n_passes = len(bucket)
        if n_passes == 1:
            breakdown = ["Rangwechsel zwischen zwei Pferden"]
        else:
            breakdown = [f"Mehrfacher Rangwechsel ({n_passes} Paar-Pässe gleichzeitig)"]
        if is_late:
            score += 10
            breakdown.append("Im Schlussabschnitt (+10)")
        if any_top3_pair:
            score += 15
            breakdown.append("Mind. ein Top-3-Paar betroffen (+15)")

        starting_numbers: list[int] = []
        for hid in horses_in_bucket:
            n = _starting_number_from_tracking_id(hid)
            if n is not None and n not in starting_numbers:
                starting_numbers.append(n)

        events.append(Event(
            center_seconds=t_center,
            start_seconds=max(t_center - PASS_WINDOW, -START_PRE_S),
            end_seconds=t_center + PASS_WINDOW,
            primary_type="pass",
            score=score,
            score_breakdown=breakdown,
            horses_involved=starting_numbers,
            notes=f"{len(bucket)} Paar-Pässe um t={t_center:.0f}s",
        ))
    return events


def detect_closing_runs(
    race_df: pd.DataFrame,
    horse_lookup: Optional[dict[int, dict]] = None,
) -> list[Event]:
    """Pferd holt >=3 Plätze in den letzten 600m (oder 60s) auf.

    rank_start kommt aus dem live-Rang am Anfang der Spätphase, rank_end aus dem
    offiziellen finish_order (basierend auf erstem P=0). So entgehen wir dem
    P=0-Tie-Problem nach der Zielüberquerung.
    """
    in_race_active = race_df[(race_df["race_seconds"] >= 0) & (race_df["P"] > 0)]
    if in_race_active.empty:
        return []

    rank_pivot = in_race_active.pivot_table(
        index="race_seconds", columns="I", values="rank", aggfunc="first"
    ).sort_index()
    p_pivot = in_race_active.pivot_table(
        index="race_seconds", columns="I", values="P", aggfunc="first"
    ).sort_index()

    horse_ids = sorted(rank_pivot.columns.tolist())
    times = rank_pivot.index.to_numpy()
    max_t = float(times[-1]) if len(times) else 0.0
    finish_order = compute_finish_order(race_df, horse_lookup)

    events: list[Event] = []
    for hid in horse_ids:
        ranks = rank_pivot[hid]
        ps = p_pivot[hid]
        valid_p = ps.dropna()
        if valid_p.empty:
            continue

        late_p_mask = ps <= CLOSING_LATE_DISTANCE_M
        if late_p_mask.any():
            window = ranks[late_p_mask].dropna()
        else:
            window = ranks[ranks.index >= (max_t - CLOSING_LATE_FALLBACK_S)].dropna()

        if len(window) < 2:
            continue

        rank_start = int(window.iloc[0])
        rank_end = finish_order.get(hid, int(window.iloc[-1]))
        improvement = rank_start - rank_end
        if improvement < CLOSING_MIN_PLACES:
            continue

        t_start = float(window.index[0])
        t_end = float(window.index[-1])

        score = 40
        breakdown = [f"Aufholjagd: {improvement} Ränge gutgemacht"]
        if rank_end <= 3:
            score += 20
            breakdown.append(f"Ankunft auf Platz {rank_end} (+20)")

        num = _starting_number_from_tracking_id(hid)

        center = (t_start + t_end) / 2
        events.append(Event(
            center_seconds=center,
            start_seconds=max(t_start - PRE_ROLL_S, -START_PRE_S),
            end_seconds=t_end,
            primary_type="closing_run",
            score=score,
            score_breakdown=breakdown,
            horses_involved=[num] if num is not None else [],
            notes=f"{hid}: Rang {rank_start}→{rank_end}",
        ))
    return events


def detect_finish_event(
    race_df: pd.DataFrame,
    horse_lookup: Optional[dict[int, dict]] = None,
) -> Event:
    """8s vor erstem P<=0 bis 2s nach letztem Pferd im Ziel."""
    in_race = race_df[race_df["race_seconds"] >= 0]
    finished = in_race[in_race["P"] <= 0]
    if finished.empty:
        # Fallback: letzte 10 Sekunden des Datensatzes
        max_t = float(in_race["race_seconds"].max())
        first_finish_t = max_t - 8.0
        last_finish_t = max_t
    else:
        first_finish_t = float(finished["race_seconds"].min())
        last_finish_t = float(finished["race_seconds"].max())

    # Pferde im Ziel: nach offiziellem finish_order Top-3 + alle die in derselben
    # Sekunde wie der Sieger das Ziel erreichen (Photo-Finish).
    horses_in_finish: list[int] = []
    if not finished.empty:
        finish_order = compute_finish_order(race_df, horse_lookup)
        first_per_horse = finished.sort_values("race_seconds").drop_duplicates("I")
        first_per_horse = first_per_horse.set_index("I")
        winner_t = float(first_per_horse["race_seconds"].min())

        ordered_hids = sorted(finish_order.keys(), key=lambda h: finish_order[h])
        top3 = ordered_hids[:3]
        photo_finish = [
            h for h in ordered_hids
            if h in first_per_horse.index
            and float(first_per_horse.loc[h, "race_seconds"]) <= winner_t + 1.0
        ]
        seen: set[str] = set()
        ordered: list[str] = []
        for h in top3 + photo_finish:
            if h not in seen:
                seen.add(h)
                ordered.append(h)
        horses_in_finish = [
            n for n in (_starting_number_from_tracking_id(h) for h in ordered)
            if n is not None
        ]

    return Event(
        center_seconds=first_finish_t,
        start_seconds=first_finish_t - FINISH_PRE_S,
        end_seconds=last_finish_t + FINISH_POST_S,
        primary_type="finish",
        score=50,
        score_breakdown=["Zieleinlauf"],
        horses_involved=horses_in_finish,
        notes="Immer-drin Finish-Cluster",
    )


# ---------------------------------------------------------------------------
# Phase 3 — Cluster und Aggregation
# ---------------------------------------------------------------------------

def _cluster_events(events: list[Event]) -> list[list[Event]]:
    """Cluster nach Event-Center-Time: <=CLUSTER_GAP_S zwischen consecutive Centers = ein Cluster.

    Start- und Finish-Events bilden jeweils ihren eigenen Cluster.
    """
    if not events:
        return []
    sorted_events = sorted(events, key=lambda e: e.center_seconds)
    clusters: list[list[Event]] = []
    current: list[Event] = []

    def _flush() -> None:
        if current:
            clusters.append(list(current))

    for ev in sorted_events:
        if ev.primary_type in {"start", "finish", "photo_finish"}:
            _flush()
            current = []
            clusters.append([ev])
            continue
        if not current:
            current = [ev]
            continue
        last_center = max(e.center_seconds for e in current)
        if ev.center_seconds - last_center <= CLUSTER_GAP_S:
            current.append(ev)
        else:
            _flush()
            current = [ev]
    _flush()
    return clusters


def _build_moment_from_cluster(
    cluster: list[Event],
    horse_lookup: dict[int, dict],
    idx: int,
) -> Moment:
    primary_types = [ev.primary_type for ev in cluster]
    primary = primary_types[0]
    # Deterministisch: häufigster Typ ist primary, Rest secondary
    if len(set(primary_types)) > 1:
        from collections import Counter
        counter = Counter(primary_types)
        primary = counter.most_common(1)[0][0]

    secondary = sorted({t for t in primary_types if t != primary})

    is_anchor = primary in {"start", "finish", "photo_finish"}
    raw_start = min(ev.start_seconds for ev in cluster)
    raw_end = max(ev.end_seconds for ev in cluster)
    if is_anchor:
        clip_start = raw_start
        clip_end = raw_end
    else:
        clip_start = raw_start - PRE_ROLL_S
        clip_end = raw_end + POST_ROLL_S
        # Harte Obergrenze: bei sehr breiten Clustern um Center-of-Mass schneiden
        if (clip_end - clip_start) > MAX_CLIP_DURATION_S:
            center_mass = float(np.mean([ev.center_seconds for ev in cluster]))
            half = MAX_CLIP_DURATION_S / 2
            clip_start = center_mass - half
            clip_end = center_mass + half
    duration = max(0.0, clip_end - clip_start)

    score = sum(ev.score for ev in cluster)
    breakdown: list[str] = []
    for ev in cluster:
        breakdown.extend(ev.score_breakdown)

    starting_numbers: list[int] = []
    for ev in cluster:
        for n in ev.horses_involved:
            if n is not None and n not in starting_numbers:
                starting_numbers.append(n)

    known: list[InvolvedHorse] = []
    unknown: list[InvolvedHorse] = []
    for n in starting_numbers:
        meta = horse_lookup.get(n)
        if meta:
            known.append(InvolvedHorse(
                horse_id=meta["horse_id"],
                name=meta.get("name"),
                role=meta.get("role"),
                finish_position=meta.get("finish_position"),
            ))
        else:
            unknown.append(InvolvedHorse(
                horse_id=-n,
                name=f"Pferd #{n}",
                role=None,
                finish_position=None,
            ))
    known.sort(key=lambda h: h.finish_position if h.finish_position is not None else 99)
    involved = known + unknown

    clip_id = f"clip_{idx:02d}_{primary}"
    return Moment(
        clip_id=clip_id,
        start_seconds=round(clip_start, 2),
        end_seconds=round(clip_end, 2),
        duration_seconds=round(duration, 2),
        primary_type=primary,
        secondary_types=secondary,
        score=score,
        score_breakdown=breakdown,
        involved_horses=involved,
    )


def aggregate_to_moments(
    events: list[Event],
    horse_lookup: dict[int, dict],
) -> list[Moment]:
    clusters = _cluster_events(events)
    moments: list[Moment] = []
    for i, cl in enumerate(clusters):
        moments.append(_build_moment_from_cluster(cl, horse_lookup, i))

    anchors = [m for m in moments if m.primary_type in {"start", "finish", "photo_finish"}]
    others = [m for m in moments if m.primary_type not in {"start", "finish", "photo_finish"}]
    others = [m for m in others if m.score >= MIN_CLUSTER_SCORE]
    others.sort(key=lambda m: m.score, reverse=True)
    slots = max(0, MAX_MOMENTS - len(anchors))
    others = others[:slots]

    # Endgültig nach Score sortieren (Anker und andere zusammen)
    final = sorted(anchors + others, key=lambda m: m.score, reverse=True)
    return final


# ---------------------------------------------------------------------------
# Backstory-Lookup
# ---------------------------------------------------------------------------

def load_backstory(path: Path) -> dict:
    with Path(path).open() as f:
        raw = json.load(f)
    # briefings/<race_id>.json hat backstory verschachtelt; backstory/<race_id>.json
    # ist die direkte Form. Wir akzeptieren beides.
    if "backstory" in raw and isinstance(raw["backstory"], dict):
        return raw["backstory"]
    return raw


def build_horse_lookup(backstory: dict, race=None) -> dict[int, dict]:
    """starting_number/prognr → {horse_id, name, role, finish_position, win_odds, narrative_tags}.

    Backstory hat Top-3 + Storyline-Pferd (reich an Kontext). data_index.Race
    deckt das ganze Feld ab (alle 8-11 Pferde) — wenn übergeben, ergänzt es die
    fehlenden Pferde mit Namen/Trainer/Quote, sodass Clips nicht "Pferd #4"
    zeigen müssen.
    """
    out: dict[int, dict] = {}

    # 1) Backstory-Pferde: voller Kontext.
    for h in backstory.get("horses", []):
        entry = h.get("entry") or {}
        starting_number = entry.get("starting_number")
        if starting_number is None:
            continue
        identity = h.get("identity") or {}
        out[int(starting_number)] = {
            "horse_id": h.get("horse_id"),
            "name": identity.get("name"),
            "role": h.get("role"),
            "finish_position": h.get("finish_position"),
            "win_odds": entry.get("win_odds"),
            "narrative_tags": h.get("narrative_tags") or [],
            "rider_name": entry.get("rider_name"),
        }

    # 2) Übrige Runner aus data_index (alle Pferde des Rennens).
    if race is not None:
        for runner in race.runners:
            num = int(runner.prognr)
            if num in out:
                continue
            out[num] = {
                "horse_id": runner.horse_id,
                "name": runner.horse_name or None,
                "role": None,
                "finish_position": runner.finish_order,
                "win_odds": runner.win_odd,
                "narrative_tags": [],
                "rider_name": None,
                "trainer": runner.trainer or None,
            }
    return out


# ---------------------------------------------------------------------------
# Top-Level
# ---------------------------------------------------------------------------

def _try_load_race(race_id: int):
    """Versucht das Race-Objekt aus data_index zu holen. None bei Fehlschlag."""
    try:
        from src.data_index import get_race
        return get_race(race_id)
    except Exception as exc:
        print(f"[moment_detector] data_index.get_race({race_id}) nicht verfügbar: {exc}",
              file=sys.stderr)
        return None


def _apply_photo_finish(events: list[Event], race, tracking_path: Path) -> Optional[dict]:
    """Wenn data_index + photo_finish Detektor zuschlägt, wird das finish-Event
    aufgewertet (primary_type → 'photo_finish', Score-Boost, Breakdown-Zeile).
    Liefert den photo_finish-Dict zurück (oder None)."""
    if race is None:
        return None
    try:
        from src.data_index.tracking_io import load_tracking as load_pf_tracking
        from src.event_detection import photo_finish
    except Exception as exc:
        print(f"[moment_detector] photo_finish nicht verfügbar: {exc}", file=sys.stderr)
        return None

    try:
        samples = load_pf_tracking(tracking_path)
        result = photo_finish.detect(race, samples)
    except Exception as exc:
        print(f"[moment_detector] photo_finish.detect Fehler: {exc}", file=sys.stderr)
        return None

    if result is None:
        return None

    for ev in events:
        if ev.primary_type != "finish":
            continue
        gap = result["details"]["min_gap_s"]
        intensity = result["intensity"]
        ev.primary_type = "photo_finish"
        ev.score = 75
        ev.score_breakdown = [
            f"Photo-Finish: Δt = {gap:.3f}s zwischen Platz 1 und 2 (Tracking-knapp + Richter-Urteil)",
            f"Intensität {intensity:.2f}",
        ]
        ev.notes = "Hybrid-Detektor: Tracking + finishtext (nk/Kopf/kurzer Kopf)"
        break
    return result


def detect_moments(
    tracking_jsonl_path: Path | str,
    backstory_json_path: Path | str,
    race_id: int,
    enrich_with_ai: bool = True,
) -> MomentPackage:
    df = load_tracking_jsonl(Path(tracking_jsonl_path))
    race_df, _race_start, _ = prepare_race_frame(df)

    backstory = load_backstory(Path(backstory_json_path))
    race = _try_load_race(race_id)
    horse_lookup = build_horse_lookup(backstory, race=race)

    events: list[Event] = []
    events.append(detect_start_event(race_df))
    events.extend(detect_pass_events(race_df, horse_lookup))
    events.extend(detect_closing_runs(race_df, horse_lookup))
    events.append(detect_finish_event(race_df, horse_lookup))

    pf_result = _apply_photo_finish(events, race, Path(tracking_jsonl_path))

    moments = aggregate_to_moments(events, horse_lookup)
    if pf_result is not None:
        # Cluster-Score-Sum hat sich durch den Boost schon angepasst, aber wir
        # ergänzen den photo_finish-Marker explizit auf Moment-Ebene.
        for m in moments:
            if m.primary_type == "photo_finish":
                gap = pf_result["details"]["min_gap_s"]
                m.score_breakdown.insert(
                    0, f"Photo-Finish: Δt {gap:.3f}s (Hybrid-Detektor)"
                )
                break

    package = MomentPackage(
        race_id=race_id,
        race_narrative="",
        moments=moments,
    )

    if enrich_with_ai:
        try:
            from src.moment_detection.ai_enrichment import (
                enrich_moments,
                generate_race_narrative,
            )
            enrich_moments(package.moments, backstory)
            narrative, narrative_fallback = generate_race_narrative(
                package.moments, backstory
            )
            package.race_narrative = narrative
            package.narrative_fallback_used = narrative_fallback
        except Exception as exc:  # pragma: no cover
            print(f"[ai_enrichment] Failed completely: {exc}", file=sys.stderr)
            for m in package.moments:
                if not m.ai_description:
                    m.ai_description = _fallback_description(m)
                    m.ai_hook = m.primary_type
                    m.ai_fallback_used = True
            package.narrative_fallback_used = True
    else:
        for m in package.moments:
            m.ai_description = _fallback_description(m)
            m.ai_hook = m.primary_type
            m.ai_fallback_used = True
        package.narrative_fallback_used = True

    return package


def _fallback_description(m: Moment) -> str:
    names = ", ".join(h.name or f"#{h.horse_id}" for h in m.involved_horses[:3])
    return f"{m.primary_type} mit {names}" if names else m.primary_type


# ---------------------------------------------------------------------------
# Pretty Print + CLI
# ---------------------------------------------------------------------------

def pretty_print_package(pkg: MomentPackage) -> None:
    print()
    print("=" * 80)
    print(f"MomentPackage für race_id={pkg.race_id}")
    print("=" * 80)

    fallback_clips = [m.clip_id for m in pkg.moments if m.ai_fallback_used]
    if fallback_clips or pkg.narrative_fallback_used:
        print("\n[!] AI-Fallbacks verwendet:")
        if fallback_clips:
            print(f"    Moments: {', '.join(fallback_clips)}")
        if pkg.narrative_fallback_used:
            print("    Race Narrative: leer (Gemini-Fehler)")

    print(f"\n{len(pkg.moments)} Moments (sortiert nach Score):\n")
    for m in pkg.moments:
        print(f"  [{m.clip_id}]  Score={m.score}  "
              f"{m.start_seconds:.1f}s → {m.end_seconds:.1f}s  ({m.duration_seconds:.1f}s)")
        print(f"      type: {m.primary_type}"
              + (f" + {m.secondary_types}" if m.secondary_types else ""))
        if m.involved_horses:
            horse_summary = ", ".join(
                f"{h.name or '?'}"
                + (f" (P{h.finish_position})" if h.finish_position else "")
                for h in m.involved_horses[:5]
            )
            print(f"      horses: {horse_summary}")
        print(f"      hook: {m.ai_hook}")
        print(f"      desc: {m.ai_description}")
        if m.score_breakdown:
            for line in m.score_breakdown:
                print(f"        - {line}")
        print()

    print("-" * 80)
    print("Race Narrative:")
    print("-" * 80)
    print(pkg.race_narrative or "(leer)")
    print()


def _resolve_paths(race_id: int) -> tuple[Path, Path]:
    """Auto-Discovery: tracking via data_index.files, backstory aus data/backstory."""
    from src.data_index import files, get_race
    race = get_race(race_id)
    tracking = files.tracking_path(race)
    backstory = Path(__file__).resolve().parents[2] / "data" / "backstory" / f"{race_id}.json"
    if not backstory.exists():
        raise FileNotFoundError(
            f"Backstory fehlt: {backstory}. Bitte erst mit "
            f"`python -m src.story.backstory_builder {race_id}` erzeugen."
        )
    return tracking, backstory


def _cli(argv: list[str]) -> int:
    args = [a for a in argv[1:] if a != "--no-ai"]
    enrich = "--no-ai" not in argv and not os.environ.get("MOMENT_NO_AI")

    if len(args) == 1:
        try:
            race_id = int(args[0])
            tracking_path, backstory_path = _resolve_paths(race_id)
        except (ValueError, FileNotFoundError, KeyError) as exc:
            print(f"Fehler: {exc}", file=sys.stderr)
            return 2
    elif len(args) == 3:
        tracking_path = Path(args[0])
        backstory_path = Path(args[1])
        race_id = int(args[2])
    else:
        print(
            "usage:\n"
            "  moment_detector.py <race_id> [--no-ai]                                  "
            "# Auto-Discovery via data_index\n"
            "  moment_detector.py <tracking_jsonl> <backstory_json> <race_id> [--no-ai] "
            "# explizite Pfade",
            file=sys.stderr,
        )
        return 2

    pkg = detect_moments(tracking_path, backstory_path, race_id, enrich_with_ai=enrich)
    pretty_print_package(pkg)

    out_dir = Path(__file__).resolve().parents[2] / "data" / "moments"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{race_id}.json"
    out_path.write_text(pkg.to_json(), encoding="utf-8")
    print(f"\n→ MomentPackage gespeichert: {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli(sys.argv))
