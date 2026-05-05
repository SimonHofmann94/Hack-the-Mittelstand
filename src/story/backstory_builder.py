"""Backstory-Builder: Aus Renndaten + Stammdaten ein BackstoryPackage bauen.

Nutzung als Bibliothek:
    from src.story.backstory_builder import build_backstory
    pkg = build_backstory(race_id, race_csv, runner_csv, horse_csv, rider_csv, perf_csv)
    print(pkg.to_json())

Nutzung als CLI:
    python -m src.story.backstory_builder <race_id>
    python src/story/backstory_builder.py <race_id>
"""

from __future__ import annotations

import math
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Optional

import pandas as pd

from src.story.backstory_schema import (
    BackstoryPackage,
    CareerStats,
    FormResult,
    FormStats,
    HeadToHead,
    HorseIdentity,
    HorsePackage,
    RaceEntry,
    RaceMeta,
    SpecialistStats,
    SuggestedNarrative,
)

# ---------------------------------------------------------------------------
# Konstanten
# ---------------------------------------------------------------------------

GENDER_MAP = {"S": "Stute", "W": "Wallach", "H": "Hengst"}
DISTANCE_TOLERANCE_M = 100
SPECIALIST_MIN_STARTS = 3
SPECIALIST_MIN_TOP3_RATE = 0.40
DEFAULT_RAW_DIR = Path(__file__).resolve().parents[2] / "data" / "raw"

# ---------------------------------------------------------------------------
# Robuste Parser-Helfer
# ---------------------------------------------------------------------------

def _to_float(value) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if not text or text.lower() in {"nan", "none"}:
        return None
    text = text.replace(",", ".")
    try:
        return float(text)
    except ValueError:
        match = re.search(r"-?\d+(?:\.\d+)?", text)
        return float(match.group(0)) if match else None


def _to_int(value) -> Optional[int]:
    f = _to_float(value)
    return int(f) if f is not None else None


def _to_place(value) -> Optional[int]:
    """horse_performance.place kann 'unpl.' oder '6' sein."""
    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    text = str(value).strip()
    if not text or text.lower() in {"nan", "none", "unpl.", "unpl", "dis", "ds"}:
        return None
    return _to_int(text)


def _to_date(value) -> Optional[datetime]:
    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    text = str(value).strip()
    if not text or text.lower() in {"nan", "none", "nat"}:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def _strip_accents(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def _str_or_none(row, key: str) -> Optional[str]:
    if row is None:
        return None
    value = row.get(key) if hasattr(row, "get") else None
    if isinstance(value, str) and value.strip():
        return value
    return None


def _map_gender(value) -> Optional[str]:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    return GENDER_MAP.get(str(value).strip())


def _track_match(a: Optional[str], b: Optional[str]) -> bool:
    if not a or not b:
        return False
    return _strip_accents(a).strip().lower() == _strip_accents(b).strip().lower()


# ---------------------------------------------------------------------------
# Renndaten-Loader
# ---------------------------------------------------------------------------

def _load_csvs(
    race_csv: Path, runner_csv: Path, horse_csv: Path, rider_csv: Path, perf_csv: Path
) -> dict[str, pd.DataFrame]:
    return {
        "race": pd.read_csv(race_csv, sep=";"),
        "runner": pd.read_csv(runner_csv, sep=";"),
        "horse": pd.read_csv(horse_csv, sep=";"),
        "rider": pd.read_csv(rider_csv, sep=";"),
        "perf": pd.read_csv(perf_csv, sep=";"),
    }


# ---------------------------------------------------------------------------
# Race-Meta
# ---------------------------------------------------------------------------

# Beobachtetes Schema in race.pdffile:
#   YYYYMMDD/YYYYMMDD_<LAND>_<TYP>_<TRACK>_<MEETINGID>_<RACENR>.pdf
# Wir wollen den 4. Token (Track) — leider ohne Umlaut.
_TRACK_PRETTY = {
    "dusseldorf": "Düsseldorf",
    "munchen": "München",
    "koln": "Köln",
    "mulheim": "Mülheim",
    "saarbrucken": "Saarbrücken",
    "jagersro": "Jägersro",
    "quakenbruck": "Quakenbrück",
    "zweibrucken": "Zweibrücken",
}


def _extract_track(race_row: pd.Series) -> Optional[str]:
    pdffile = race_row.get("pdffile")
    if isinstance(pdffile, str) and "_" in pdffile:
        basename = pdffile.split("/")[-1]
        tokens = basename.replace(".pdf", "").split("_")
        if len(tokens) >= 4:
            raw = tokens[3]
            return _TRACK_PRETTY.get(raw.lower(), raw)
    sharecode = race_row.get("tpd_sharecode")
    if isinstance(sharecode, str) and len(sharecode) >= 2:
        prefix = sharecode[:2].upper()
        return {"DD": "Düsseldorf", "MU": "München", "KO": "Köln"}.get(prefix)
    return None


def _build_race_meta(race_row: pd.Series, runner_count_actual: int) -> RaceMeta:
    purse_value = race_row.get("purse")
    prize = _to_float(purse_value)
    return RaceMeta(
        race_id=int(race_row["id"]),
        title=race_row.get("title") if isinstance(race_row.get("title"), str) else None,
        date=str(race_row["date"]) if pd.notna(race_row.get("date")) else None,
        track=_extract_track(race_row),
        distance_m=_to_int(race_row.get("distance")),
        surface=race_row.get("tracktype") if isinstance(race_row.get("tracktype"), str) else None,
        track_condition=race_row.get("trackcondition") if isinstance(race_row.get("trackcondition"), str) else None,
        race_class=race_row.get("class") if isinstance(race_row.get("class"), str) else None,
        prize_money_eur=prize,
        runner_count=_to_int(race_row.get("runnercount")) or runner_count_actual,
        official_finish_time=race_row.get("finishtime") if isinstance(race_row.get("finishtime"), str) else None,
    )


# ---------------------------------------------------------------------------
# Aggregate aus horse_performance (vor dem Renn-Datum)
# ---------------------------------------------------------------------------

def _prior_perf(perf: pd.DataFrame, horse_id: int, race_date: datetime) -> pd.DataFrame:
    subset = perf[perf["horse_id"] == horse_id].copy()
    if subset.empty:
        return subset
    subset["_date"] = subset["date"].map(_to_date)
    subset["_place"] = subset["place"].map(_to_place)
    subset["_distance"] = subset["distance"].map(_to_int)
    subset["_runnercount"] = subset["runnercount"].map(_to_int)
    subset["_odd"] = subset["odd"].map(_to_float)
    subset["_prize"] = subset["raceprizemoney"].map(_to_float)
    subset["_race_id"] = subset["race_id"].map(_to_int)
    cutoff = race_date.date()
    subset = subset[subset["_date"].map(lambda d: d is not None and d.date() < cutoff)]
    return subset.sort_values("_date", ascending=False)


def build_career_stats(prior: pd.DataFrame, race_date: datetime) -> CareerStats:
    if prior.empty:
        return CareerStats(0, 0, 0, 0.0, 0.0, 0.0, None, None, None)
    starts = len(prior)
    wins = int((prior["_place"] == 1).sum())
    top3 = int(prior["_place"].isin([1, 2, 3]).sum())
    prize = float(prior["_prize"].fillna(0).sum())
    first = prior["_date"].min()
    win_rows = prior[prior["_place"] == 1]
    last_win = win_rows["_date"].max() if not win_rows.empty else None
    days_since_last_win = (race_date.date() - last_win.date()).days if last_win else None
    return CareerStats(
        total_starts=starts,
        wins=wins,
        places_top3=top3,
        win_rate_pct=round(100 * wins / starts, 1) if starts else 0.0,
        place_rate_pct=round(100 * top3 / starts, 1) if starts else 0.0,
        career_prize_money_eur=round(prize, 2),
        first_career_start=first.date().isoformat() if first is not None else None,
        last_win_date=last_win.date().isoformat() if last_win is not None else None,
        days_since_last_win=days_since_last_win,
    )


def build_form_stats(prior: pd.DataFrame, race_date: datetime) -> FormStats:
    if prior.empty:
        return FormStats(last_5_results=[], form_trend="unknown", days_since_last_race=None, consecutive_top3_count=0)
    last5 = prior.head(5)
    results: list[FormResult] = []
    for _, row in last5.iterrows():
        # pandas castet object-Spalten mit None-Werten gerne zurück auf float —
        # explizit auf int normalisieren, damit JSON keine 9.0 statt 9 ausgibt.
        results.append(
            FormResult(
                date=row["_date"].date().isoformat() if row["_date"] is not None else None,
                track=row.get("track") if isinstance(row.get("track"), str) else None,
                distance_m=_to_int(row["_distance"]),
                place=_to_int(row["_place"]),
                field_size=_to_int(row["_runnercount"]),
                odds=round(row["_odd"] / 100, 2) if row["_odd"] is not None and not (isinstance(row["_odd"], float) and math.isnan(row["_odd"])) else None,
            )
        )
    last_date = last5.iloc[0]["_date"]
    days_since_last_race = (race_date.date() - last_date.date()).days if last_date is not None else None
    consec = 0
    for r in results:
        if r.place is not None and r.place <= 3:
            consec += 1
        else:
            break
    places_for_trend = [r.place for r in results if r.place is not None]
    trend = _form_trend(places_for_trend)
    return FormStats(
        last_5_results=results,
        form_trend=trend,
        days_since_last_race=days_since_last_race,
        consecutive_top3_count=consec,
    )


def _form_trend(places: list[int]) -> str:
    if len(places) < 3:
        return "unknown"
    split = max(1, len(places) // 2)
    recent = places[:split]
    older = places[split:]
    if not recent or not older:
        return "unknown"
    recent_avg = sum(recent) / len(recent)
    older_avg = sum(older) / len(older)
    if recent_avg + 1.0 < older_avg:
        return "improving"
    if recent_avg > older_avg + 1.0:
        return "declining"
    return "stable"


def build_specialist_stats(
    prior: pd.DataFrame, race_track: Optional[str], race_distance: Optional[int]
) -> SpecialistStats:
    track_starts = track_top3 = track_wins = 0
    if race_track and not prior.empty:
        track_rows = prior[prior["track"].map(lambda t: _track_match(t, race_track))]
        track_starts = len(track_rows)
        track_top3 = int(track_rows["_place"].isin([1, 2, 3]).sum())
        track_wins = int((track_rows["_place"] == 1).sum())
    dist_starts = dist_top3 = 0
    if race_distance and not prior.empty:
        dist_rows = prior[
            prior["_distance"].map(
                lambda d: d is not None and abs(d - race_distance) <= DISTANCE_TOLERANCE_M
            )
        ]
        dist_starts = len(dist_rows)
        dist_top3 = int(dist_rows["_place"].isin([1, 2, 3]).sum())
    is_track = (
        track_starts >= SPECIALIST_MIN_STARTS
        and (track_top3 / track_starts) >= SPECIALIST_MIN_TOP3_RATE
    )
    is_dist = (
        dist_starts >= SPECIALIST_MIN_STARTS
        and (dist_top3 / dist_starts) >= SPECIALIST_MIN_TOP3_RATE
    )
    return SpecialistStats(
        this_track_starts=track_starts,
        this_track_top3=track_top3,
        this_track_wins=track_wins,
        this_distance_starts=dist_starts,
        this_distance_top3=dist_top3,
        is_track_specialist=is_track,
        is_distance_specialist=is_dist,
    )


def build_head_to_head(
    horse_id: int,
    horse_name: Optional[str],
    opponents: list[tuple[int, Optional[str]]],
    perf_by_horse: dict[int, pd.DataFrame],
) -> list[HeadToHead]:
    """Match über gemeinsame race_id in horse_performance.

    Vorher NaN/0 race_ids ausfiltern und auf race_id deduplizieren, sonst entsteht ein
    kartesisches Produkt bei mehrfachen Einträgen.
    """
    me = perf_by_horse.get(horse_id)
    if me is None or me.empty:
        return []
    me = me[me["_race_id"].notna() & (me["_race_id"] != 0)].drop_duplicates(subset=["_race_id"])
    if me.empty:
        return []
    me_slim = me[["_race_id", "_place"]].rename(columns={"_place": "place_me"})
    out: list[HeadToHead] = []
    for opp_id, opp_name in opponents:
        if opp_id == horse_id:
            continue
        opp = perf_by_horse.get(opp_id)
        if opp is None or opp.empty:
            out.append(HeadToHead(opp_name, opp_id, 0, 0, 0))
            continue
        opp = opp[opp["_race_id"].notna() & (opp["_race_id"] != 0)].drop_duplicates(subset=["_race_id"])
        opp_slim = opp[["_race_id", "_place"]].rename(columns={"_place": "place_opp"})
        merged = me_slim.merge(opp_slim, on="_race_id", how="inner")
        meetings = len(merged)
        wins = int(((merged["place_me"].notna()) & (merged["place_opp"].notna()) & (merged["place_me"] < merged["place_opp"])).sum())
        losses = int(((merged["place_me"].notna()) & (merged["place_opp"].notna()) & (merged["place_me"] > merged["place_opp"])).sum())
        out.append(HeadToHead(opp_name, opp_id, meetings, wins, losses))
    return out


# ---------------------------------------------------------------------------
# Narrative Tags
# ---------------------------------------------------------------------------

def derive_narrative_tags(
    horse_id: int,
    role: str,
    win_odds: Optional[float],
    finish_position: Optional[int],
    age: Optional[int],
    career: CareerStats,
    form: FormStats,
    specialist: SpecialistStats,
) -> list[str]:
    tags: list[str] = []

    if win_odds is not None:
        if win_odds < 3.0:
            tags.append("favorite")
        elif win_odds < 5.0:
            tags.append("co_favorite")
        elif win_odds < 15.0:
            tags.append("mid_field")
        elif win_odds < 30.0:
            tags.append("outsider")
        else:
            tags.append("extreme_outsider")

    if form.consecutive_top3_count >= 3:
        tags.append("hot_streak")
    if form.form_trend == "improving":
        tags.append("improving_form")
    elif form.form_trend == "declining":
        tags.append("declining_form")

    if career.total_starts == 0:
        tags.append("debut")
    if career.total_starts >= 5 and career.wins == 0:
        tags.append("maiden_seeking_first_win")
    if career.days_since_last_win is not None:
        if career.days_since_last_win > 365:
            tags.append("comeback_long_drought")
        elif career.days_since_last_win > 180:
            tags.append("comeback_drought")

    if specialist.is_track_specialist:
        tags.append("track_specialist")
    if specialist.is_distance_specialist:
        tags.append("distance_specialist")

    if age is not None:
        if age <= 3:
            tags.append("young_talent")
        elif age >= 9:
            tags.append("veteran")

    if finish_position == 1 and win_odds is not None and win_odds >= 15:
        tags.append("upset_winner")
    if finish_position == 1 and win_odds is not None and win_odds < 3:
        tags.append("favorite_won")
    if win_odds is not None and win_odds < 3 and finish_position is not None and finish_position > 3:
        tags.append("favorite_failed")

    return tags


def derive_race_storylines(all_horse_data: list[dict]) -> list[str]:
    """all_horse_data enthält Aggregate für ALLE Pferde des Rennens, nicht nur Top-3."""
    storylines: list[str] = []
    winner = next((h for h in all_horse_data if h["finish_position"] == 1), None)
    if winner and winner.get("win_odds") is not None and winner["win_odds"] >= 15:
        storylines.append("upset_race")
    if winner and winner.get("win_odds") is not None and winner["win_odds"] < 3:
        storylines.append("favorite_won")
    favorites_failed = [
        h for h in all_horse_data
        if h.get("win_odds") is not None
        and h["win_odds"] < 3
        and h.get("finish_position") is not None
        and h["finish_position"] > 3
    ]
    if favorites_failed:
        storylines.append("favorite_disappointed")
    if winner and winner.get("age") is not None and winner["age"] >= 9:
        storylines.append("veteran_winner")
    if winner and winner.get("age") is not None and winner["age"] <= 3:
        storylines.append("young_winner")
    if winner and winner.get("specialist") and winner["specialist"].is_track_specialist:
        storylines.append("home_track_dominance")
    return storylines


def generate_narratives(horse_packages: list[HorsePackage]) -> list[SuggestedNarrative]:
    out: list[SuggestedNarrative] = []
    winner = next((h for h in horse_packages if h.finish_position == 1), None)
    second = next((h for h in horse_packages if h.finish_position == 2), None)

    if winner:
        if winner.specialist.is_track_specialist:
            out.append(SuggestedNarrative(
                angle="track_dominance",
                headline=f"{winner.identity.name} kennt diesen Kurs auswendig",
                supporting_data=[
                    f"this_track_starts: {winner.specialist.this_track_starts}",
                    f"this_track_top3: {winner.specialist.this_track_top3}",
                    f"this_track_wins: {winner.specialist.this_track_wins}",
                ],
            ))
        if "upset_winner" in winner.narrative_tags:
            out.append(SuggestedNarrative(
                angle="upset",
                headline=f"Außenseiter {winner.identity.name} schockt das Feld",
                supporting_data=[
                    f"win_odds: {winner.entry.win_odds}",
                    f"finish_position: {winner.finish_position}",
                ],
            ))
        if "comeback_long_drought" in winner.narrative_tags:
            out.append(SuggestedNarrative(
                angle="comeback",
                headline=f"Nach langer Durststrecke: {winner.identity.name} ist zurück",
                supporting_data=[
                    f"days_since_last_win: {winner.career.days_since_last_win}",
                    f"last_win_date: {winner.career.last_win_date}",
                ],
            ))

    if second and second.entry.win_odds is not None and second.entry.win_odds >= 20:
        out.append(SuggestedNarrative(
            angle="outsider_almost_did_it",
            headline=f"{second.identity.name} verpasst die Sensation um Haaresbreite",
            supporting_data=[
                f"win_odds: {second.entry.win_odds}",
                f"finish_position: {second.finish_position}",
            ],
        ))

    return out


# ---------------------------------------------------------------------------
# Auswahl-Logik
# ---------------------------------------------------------------------------

def _select_horses(
    runner_for_race: pd.DataFrame,
    horse_df: pd.DataFrame,
    prior_perf_provider,
    race_date: datetime,
) -> list[tuple[int, str]]:
    """Liefert (horse_id, role) für die ins Paket aufgenommenen Pferde.

    Reihenfolge: Top-3, dann Quoten-Favorit (falls außerhalb Top-3),
    dann max ein Storyline-Pferd (Veteran/Debütant/Long-Comeback).
    """
    selected: list[tuple[int, str]] = []
    chosen: set[int] = set()

    podium = runner_for_race.dropna(subset=["finishorder"]).copy()
    podium["_finish"] = podium["finishorder"].map(_to_int)
    podium = podium[podium["_finish"].isin([1, 2, 3])].sort_values("_finish")
    for _, row in podium.iterrows():
        place = int(row["_finish"])
        role = "winner" if place == 1 else "podium"
        hid = int(row["horse_id"])
        selected.append((hid, role))
        chosen.add(hid)

    runner_for_race = runner_for_race.copy()
    runner_for_race["_odds"] = runner_for_race["winodd"].map(
        lambda v: _to_float(v) / 100 if _to_float(v) is not None else None
    )
    runner_for_race["_finish"] = runner_for_race["finishorder"].map(_to_int)

    favs = runner_for_race[
        runner_for_race["_odds"].map(lambda v: v is not None and v < 3.0)
    ].sort_values("_odds")
    for _, row in favs.iterrows():
        finish = row["_finish"]
        hid = int(row["horse_id"])
        if hid in chosen:
            continue
        if finish is None or finish > 3:
            selected.append((hid, "favorite_failed"))
            chosen.add(hid)
            break

    storyline_horse = _find_storyline_horse(
        runner_for_race, horse_df, chosen, prior_perf_provider, race_date
    )
    if storyline_horse:
        selected.append(storyline_horse)

    return selected


def _find_storyline_horse(
    runner_for_race: pd.DataFrame,
    horse_df: pd.DataFrame,
    chosen: set[int],
    prior_perf_provider,
    race_date: datetime,
) -> Optional[tuple[int, str]]:
    """Wählt EIN Pferd mit besonderer Storyline aus, wenn sonst nicht im Paket.

    Priorität: Veteran (>=9) → Debütant (0 prior starts) → Long-Comeback (>365d ohne Sieg).
    """
    horse_lookup = horse_df.set_index("id")
    candidates: list[tuple[int, str, int]] = []  # (hid, role, priority)

    for _, row in runner_for_race.iterrows():
        hid = int(row["horse_id"])
        if hid in chosen:
            continue
        try:
            h = horse_lookup.loc[hid]
        except KeyError:
            continue
        age = _to_int(h.get("age"))
        if age is not None and age >= 9:
            candidates.append((hid, "notable_veteran", 0))
            continue
        prior = prior_perf_provider(hid)
        if prior.empty:
            candidates.append((hid, "notable_debut", 1))
            continue
        win_rows = prior[prior["_place"] == 1]
        if not win_rows.empty:
            last_win = win_rows["_date"].max()
            if last_win is not None:
                drought = (race_date.date() - last_win.date()).days
                if drought > 365:
                    candidates.append((hid, "notable_comeback", 2))

    if not candidates:
        return None
    candidates.sort(key=lambda c: c[2])
    return (candidates[0][0], candidates[0][1])


# ---------------------------------------------------------------------------
# Hauptfunktion
# ---------------------------------------------------------------------------

def build_backstory(
    race_id: int,
    race_csv: Path,
    runner_csv: Path,
    horse_csv: Path,
    rider_csv: Path,
    perf_csv: Path,
) -> BackstoryPackage:
    data = _load_csvs(race_csv, runner_csv, horse_csv, rider_csv, perf_csv)
    race_df = data["race"]
    runner_df = data["runner"]
    horse_df = data["horse"]
    rider_df = data["rider"]
    perf_df = data["perf"]

    race_rows = race_df[race_df["id"] == race_id]
    if race_rows.empty:
        raise ValueError(f"race_id {race_id} nicht in race.csv gefunden")
    race_row = race_rows.iloc[0]
    race_date = _to_date(race_row.get("date")) or datetime.utcnow()

    runner_for_race = runner_df[runner_df["race_id"] == race_id].copy()
    if runner_for_race.empty:
        raise ValueError(f"keine Runner-Einträge für race_id {race_id}")

    horse_lookup = horse_df.set_index("id")
    rider_lookup = rider_df.set_index("id")

    perf_by_horse: dict[int, pd.DataFrame] = {}

    def _get_prior(hid: int) -> pd.DataFrame:
        if hid not in perf_by_horse:
            perf_by_horse[hid] = _prior_perf(perf_df, hid, race_date)
        return perf_by_horse[hid]

    selected = _select_horses(runner_for_race, horse_df, _get_prior, race_date)
    selected_ids = [hid for hid, _ in selected]
    selected_names: dict[int, Optional[str]] = {}

    all_horse_aggregates: list[dict] = []
    for _, row in runner_for_race.iterrows():
        hid = int(row["horse_id"])
        prior = _get_prior(hid)
        win_odds = _to_float(row.get("winodd"))
        win_odds = win_odds / 100 if win_odds is not None else None
        finish = _to_int(row.get("finishorder"))
        try:
            h = horse_lookup.loc[hid]
        except KeyError:
            h = None
        age = _to_int(h.get("age")) if h is not None else None
        race_meta_track = _extract_track(race_row)
        race_distance = _to_int(race_row.get("distance"))
        career = build_career_stats(prior, race_date)
        spec = build_specialist_stats(prior, race_meta_track, race_distance)
        all_horse_aggregates.append({
            "horse_id": hid,
            "win_odds": win_odds,
            "finish_position": finish,
            "age": age,
            "specialist": spec,
            "career": career,
        })

    horse_packages: list[HorsePackage] = []
    for hid, role in selected:
        runner_row = runner_for_race[runner_for_race["horse_id"] == hid].iloc[0]
        try:
            h = horse_lookup.loc[hid]
        except KeyError:
            h = None
        rider_id = _to_int(runner_row.get("rider_id"))
        try:
            rider_row = rider_lookup.loc[rider_id] if rider_id is not None else None
        except KeyError:
            rider_row = None
        rider_name = rider_row["name"] if rider_row is not None and isinstance(rider_row.get("name"), str) else None

        win_odds_raw = _to_float(runner_row.get("winodd"))
        win_odds = win_odds_raw / 100 if win_odds_raw is not None else None
        finish = _to_int(runner_row.get("finishorder"))

        identity = HorseIdentity(
            name=_str_or_none(h, "name"),
            age=_to_int(h.get("age")) if h is not None else None,
            gender=_map_gender(h.get("gender") if h is not None else None),
            sire=_str_or_none(h, "sire"),
            dam=_str_or_none(h, "dam"),
            trainer=_str_or_none(h, "trainer"),
            owner=_str_or_none(h, "owner"),
            birth_country=_str_or_none(h, "birthcountry"),
        )
        selected_names[hid] = identity.name

        entry = RaceEntry(
            starting_box=_to_int(runner_row.get("startbox")),
            starting_number=_to_int(runner_row.get("startnr")),
            win_odds=round(win_odds, 2) if win_odds is not None else None,
            weight_kg=_to_float(runner_row.get("weight")),
            rider_name=rider_name,
        )

        prior = _get_prior(hid)
        career = build_career_stats(prior, race_date)
        form = build_form_stats(prior, race_date)
        race_meta_track = _extract_track(race_row)
        race_distance = _to_int(race_row.get("distance"))
        specialist = build_specialist_stats(prior, race_meta_track, race_distance)

        valid_roles = {
            "winner", "podium", "favorite_failed",
            "notable_veteran", "notable_debut", "notable_comeback", "notable_horse",
        }
        if role == "notable_veteran" and identity.age is None:
            role = "notable_horse"
        if role not in valid_roles:
            role = "notable_horse"

        tags = derive_narrative_tags(
            horse_id=hid,
            role=role,
            win_odds=win_odds,
            finish_position=finish,
            age=identity.age,
            career=career,
            form=form,
            specialist=specialist,
        )

        horse_packages.append(HorsePackage(
            horse_id=hid,
            identity=identity,
            entry=entry,
            finish_position=finish,
            role=role,
            career=career,
            form=form,
            specialist=specialist,
            head_to_head=[],
            narrative_tags=tags,
        ))

    # Head-to-head erst füllen, wenn alle ausgewählten Pferde bekannt sind
    for pkg in horse_packages:
        opponents = [
            (hid, selected_names.get(hid))
            for hid in selected_ids
            if hid != pkg.horse_id
        ]
        pkg.head_to_head = build_head_to_head(
            horse_id=pkg.horse_id,
            horse_name=pkg.identity.name,
            opponents=opponents,
            perf_by_horse=perf_by_horse,
        )

    race_meta = _build_race_meta(race_row, runner_count_actual=len(runner_for_race))
    race_storylines = derive_race_storylines(all_horse_aggregates)
    suggested = generate_narratives(horse_packages)

    return BackstoryPackage(
        race_meta=race_meta,
        horses=horse_packages,
        race_storylines=race_storylines,
        suggested_narratives=suggested,
    )


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _default_paths() -> dict[str, Path]:
    return {
        "race_csv": DEFAULT_RAW_DIR / "race.csv",
        "runner_csv": DEFAULT_RAW_DIR / "runner.csv",
        "horse_csv": DEFAULT_RAW_DIR / "horse.csv",
        "rider_csv": DEFAULT_RAW_DIR / "rider.csv",
        "perf_csv": DEFAULT_RAW_DIR / "horse_performance.csv",
    }


def _cli(argv: list[str]) -> int:
    if len(argv) < 2:
        print("usage: backstory_builder.py <race_id> [--paths-dir DIR]", file=sys.stderr)
        return 2
    race_id = int(argv[1])
    paths = _default_paths()
    pkg = build_backstory(race_id=race_id, **paths)
    print(pkg.to_json())
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli(sys.argv))
