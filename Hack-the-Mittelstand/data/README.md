# Daten — Pfad-Konvention

Rohdaten werden **nicht** ins Repo committet (~1 GB Video + Tracking + CSVs).

## Setup

Per Symlink den lokalen `Daten/`-Ordner unter `data/raw/` verfügbar machen:

```bash
ln -s "$(pwd)/../hack-the-mittelstand/Daten" data/raw
# oder absoluter Pfad:
ln -s /Users/<you>/Projects/hack-the-mittelstand/Daten data/raw
```

## Inhalt von `data/raw/`

| Datei / Muster | Inhalt | Layer |
|---|---|---|
| `*.mp4` | Renn-Video-Cuts (Düsseldorf 25.04., München 19.04., je R1–R7) | 4 (Render) |
| `2026-04-XX <Bahn> Rx.points.ashx.json` | Tracking JSONL, 1 Hz, cm-genau, P=Distanz-zum-Ziel | 1 (Event Detection) |
| `race_*.csv` | Renn-Stammdaten (60 Spalten, u.a. winpoolsize, tendency, finishtime) | 2 (Story) |
| `runner_*.csv` | Pferd-pro-Rennen (53 Spalten, winodd-Zeitreihe, finishtext, jockeycolour) | 2 (Story) |
| `horse_*.csv` | Pferd-Stammdaten | 2 (Story) |
| `horse_performance_*.csv` | 1008 historische Starts → Comeback-/Underdog-Stories | 2 (Story) |
| `rider_*.csv` | 34 Reiter (Name, Land) — nur zum Joinen | 2 (Story) |
| `GX-RP-*.pdf` | Gmax Race Point Data Feed Specification (Schema-Referenz) | Doku |

## Schema-Samples

Kleine Köpfe der CSVs/JSONs liegen unter [`samples/`](./samples/) und sind committet,
damit Claude und Team das Schema sehen ohne Rohdaten ziehen zu müssen.

## Datums-Konvention der Tracking-Files

Beobachtung: Es gibt zwei Dateinamens-Varianten für Düsseldorf 25.04.:
- `2026-04-25 DUS Rx.points.ashx.json` (ISO)
- `2026-25-04 DUS Rx.points.ashx.json` (DE-Reihenfolge)

→ **Vor Pipeline-Start prüfen**, ob inhaltlich identisch oder Duplikat. Für Layer 1 nur eine Variante verwenden.

## Sync-Hinweis

Renndaten (CSV) sind Snapshots vom 28./29. April und enthalten Düsseldorf 25.04. Tracking + Videos für Düsseldorf 25.04. sind ebenfalls vorhanden → **das ist der End-to-End-Renntag**. München 19.04. hat Tracking + Videos, aber CSV-Match unklar.
