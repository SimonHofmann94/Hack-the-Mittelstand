"""Race + Runner Dataclasses, geladen aus dem 29.04-Snapshot."""
from __future__ import annotations

import csv
from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache
from pathlib import Path

DATA_ROOT = Path(__file__).resolve().parents[2] / "data" / "raw"
RUNNER_CSV = DATA_ROOT / "runner_202604291739.csv"
RACE_CSV = DATA_ROOT / "race_202604291739.csv"
HORSE_CSV = DATA_ROOT / "horse_202604291740.csv"

TRACK_NAME = {"MUN": "München", "DUS": "Düsseldorf"}
TRACK_CODE = {v: k for k, v in TRACK_NAME.items()}


@dataclass
class Runner:
    horse_id: int
    prognr: int
    finish_order: int | None
    finish_text: str
    win_odd: float | None      # Quoten in CSV als ganze Zahlen (1010 → 10.10)
    jockey_colour: str
    horse_name: str = ""
    trainer: str = ""


@dataclass
class Race:
    race_id: int
    date: date
    track_name: str
    track_code: str
    number: int
    title: str
    race_class: str
    distance_m: int
    runners: list[Runner] = field(default_factory=list)

    @property
    def winner(self) -> Runner | None:
        for r in self.runners:
            if r.finish_order == 1:
                return r
        return None

    def runner_by_prognr(self, prognr: int) -> Runner | None:
        for r in self.runners:
            if r.prognr == prognr:
                return r
        return None


def _to_int(s: str | None) -> int | None:
    if not s:
        return None
    try:
        return int(s)
    except ValueError:
        return None


def _to_odd(s: str | None) -> float | None:
    """winodd in CSV: '1010' → 10.10. Leerer String → None."""
    n = _to_int(s)
    return n / 100.0 if n is not None else None


@lru_cache(maxsize=1)
def _load_horse_lookup() -> dict[int, dict]:
    """horse_id → {name, trainer, ...} aus horse.csv."""
    out: dict[int, dict] = {}
    with HORSE_CSV.open(encoding="utf-8") as f:
        for row in csv.DictReader(f, delimiter=";"):
            hid = _to_int(row.get("id"))
            if hid is not None:
                out[hid] = row
    return out


@lru_cache(maxsize=1)
def load_races() -> list[Race]:
    """Lädt alle 14 Rennen mit ihren Runners. Cached pro Prozess."""
    horse_lookup = _load_horse_lookup()

    races_by_id: dict[int, Race] = {}
    with RACE_CSV.open(encoding="utf-8") as f:
        for row in csv.DictReader(f, delimiter=";"):
            rid = _to_int(row.get("id"))
            if rid is None:
                continue
            running = row.get("runningdate") or ""
            d = date.fromisoformat(running[:10]) if running else date(1970, 1, 1)
            track_name = "München" if d == date(2026, 4, 19) else "Düsseldorf"
            races_by_id[rid] = Race(
                race_id=rid,
                date=d,
                track_name=track_name,
                track_code=TRACK_CODE[track_name],
                number=int(row.get("number") or 0),
                title=(row.get("title") or "").strip(),
                race_class=(row.get("class") or "").strip(),
                distance_m=int(row.get("distance") or 0),
            )

    with RUNNER_CSV.open(encoding="utf-8") as f:
        for row in csv.DictReader(f, delimiter=";"):
            rid = _to_int(row.get("race_id"))
            if rid is None or rid not in races_by_id:
                continue
            hid = _to_int(row.get("horse_id"))
            prognr = _to_int(row.get("prognr"))
            if hid is None or prognr is None:
                continue
            horse_row = horse_lookup.get(hid, {})
            races_by_id[rid].runners.append(
                Runner(
                    horse_id=hid,
                    prognr=prognr,
                    finish_order=_to_int(row.get("finishorder")),
                    finish_text=(row.get("finishtext") or "").strip(),
                    win_odd=_to_odd(row.get("winodd")),
                    jockey_colour=(row.get("jockeycolour") or "").strip(),
                    horse_name=(horse_row.get("name") or "").strip(),
                    trainer=(horse_row.get("trainer") or "").strip(),
                )
            )

    for race in races_by_id.values():
        race.runners.sort(key=lambda r: (r.finish_order or 999, r.prognr))

    return sorted(races_by_id.values(), key=lambda r: (r.date, r.number))


def get_race(race_id: int) -> Race:
    """Einzel-Race-Lookup. Wirft KeyError wenn unbekannt."""
    for race in load_races():
        if race.race_id == race_id:
            return race
    raise KeyError(f"Unknown race_id: {race_id}")
