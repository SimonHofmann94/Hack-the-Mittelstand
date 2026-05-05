"""Orchestrator über alle Rennen: Backstory + Moments + AI-Anreicherung.

Aufruf:
    python -m src.moment_detection.run                 # alle 14 Rennen, ohne AI
    python -m src.moment_detection.run --ai            # alle 14 Rennen, mit Gemini
    python -m src.moment_detection.run 2652576         # einzelnes Rennen, ohne AI
    python -m src.moment_detection.run 2652576 --ai    # einzelnes Rennen mit AI

Schreibt nach:
    data/backstory/<race_id>.json   (auto-generiert wenn fehlt)
    data/moments/<race_id>.json
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from src.data_index import files, get_race, load_races
from src.moment_detection.moment_detector import detect_moments

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKSTORY_DIR = PROJECT_ROOT / "data" / "backstory"
MOMENTS_DIR = PROJECT_ROOT / "data" / "moments"


def ensure_backstory(race_id: int) -> Path:
    """Lädt oder erzeugt data/backstory/<race_id>.json. Liefert den Pfad."""
    out = BACKSTORY_DIR / f"{race_id}.json"
    if out.exists():
        return out

    from src.story.backstory_builder import build_backstory, _default_paths
    pkg = build_backstory(race_id=race_id, **_default_paths())
    BACKSTORY_DIR.mkdir(parents=True, exist_ok=True)
    out.write_text(pkg.to_json(), encoding="utf-8")
    return out


def process_race(race_id: int, enrich_with_ai: bool) -> dict | None:
    """Backstory + Moments + (optional) AI für ein Rennen."""
    try:
        race = get_race(race_id)
    except KeyError:
        print(f"  ⚠ {race_id}: unbekannt", file=sys.stderr)
        return None
    try:
        tracking_path = files.tracking_path(race)
    except FileNotFoundError:
        print(f"  ⚠ {race_id} {race.track_code} R{race.number}: Tracking fehlt — übersprungen",
              file=sys.stderr)
        return None

    backstory_path = ensure_backstory(race_id)
    pkg = detect_moments(tracking_path, backstory_path, race_id, enrich_with_ai=enrich_with_ai)

    MOMENTS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = MOMENTS_DIR / f"{race_id}.json"
    out_path.write_text(pkg.to_json(), encoding="utf-8")

    return {
        "race": race,
        "package": pkg,
        "out_path": out_path,
    }


def _summary_line(result: dict) -> str:
    race = result["race"]
    pkg = result["package"]
    pf = next((m for m in pkg.moments if m.primary_type == "photo_finish"), None)
    top = max(pkg.moments, key=lambda m: m.score) if pkg.moments else None
    pf_marker = "⭐" if pf else "  "
    pf_info = f"  PF Δt={pf.score_breakdown[0].split('Δt ')[1].split(' ')[0]}" if pf else ""
    top_info = f"top={top.score} ({top.primary_type})" if top else "top=?"
    fallbacks = sum(1 for m in pkg.moments if m.ai_fallback_used)
    fb_info = f"  fallbacks={fallbacks}" if fallbacks else ""
    return (
        f"  {pf_marker} {race.race_id}  {race.track_code} R{race.number}  "
        f"{race.title[:48]:<48}  moments={len(pkg.moments)}  {top_info}{pf_info}{fb_info}"
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("race_id", nargs="?", type=int,
                        help="Einzelnes Rennen (sonst alle)")
    parser.add_argument("--ai", action="store_true",
                        help="Gemini-Anreicherung aktivieren (sonst Template-Fallbacks)")
    args = parser.parse_args()

    races = load_races()
    if args.race_id is not None:
        races = [r for r in races if r.race_id == args.race_id]
        if not races:
            print(f"Race {args.race_id} unbekannt.", file=sys.stderr)
            return 1

    mode = "mit Gemini" if args.ai else "ohne AI (Templates)"
    print(f"Verarbeite {len(races)} Rennen — {mode}")
    print()

    results: list[dict] = []
    pf_count = 0
    for race in races:
        result = process_race(race.race_id, enrich_with_ai=args.ai)
        if result is None:
            continue
        results.append(result)
        print(_summary_line(result))
        if any(m.primary_type == "photo_finish" for m in result["package"].moments):
            pf_count += 1

    print()
    print(f"Photo-Finishes: {pf_count}/{len(results)}")
    print(f"MomentPackages geschrieben nach: {MOMENTS_DIR}/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
