# Event-Schema — Schnittstelle Layer 1 → Story-Merger

> Vertrag zwischen Person A (Tracking/Audio-Event-Detection) und dem
> Story-Merger (`src/story/clip_briefing.py`). Wer eines der Felder umbenennt
> oder Format ändert, sagt Bescheid — alles andere bricht stillschweigend.

## Datei-Konvention

Pro Rennen eine Datei:

```
data/events/<race_id>.json
```

Beispiel: `data/events/2655216.json`.

## Top-Level

```json
{
  "race_id": 2655216,
  "race_start_iso": "2026-04-25T14:00:30.0Z",
  "video_start_iso": "2026-04-25T13:59:00.0Z",
  "events": [ ... ]
}
```

| Feld | Typ | Pflicht | Bedeutung |
|---|---|---|---|
| `race_id` | int | ja | Join-Key auf `runner.race_id` und Backstory |
| `race_start_iso` | str | ja | UTC-Zeitstempel des Rennstarts (Box auf) |
| `video_start_iso` | str | nein | UTC-Zeitstempel des Videoanfangs — für Cut-Offsets relevant |
| `events` | list | ja | siehe unten, sortiert nach `t_rel_s` aufsteigend |

## Event-Objekt

```json
{
  "t_rel_s": 156.0,
  "t_iso": "2026-04-25T14:03:06.0Z",
  "event_type": "photo_finish",
  "intensity": 0.95,
  "horses_involved": [3486086, 2938058, 3720680],
  "clip_window_s": [-5.0, 3.0],
  "details": {
    "min_gap_m": 0.4,
    "leaders": [3486086, 2938058]
  }
}
```

| Feld | Typ | Pflicht | Bedeutung |
|---|---|---|---|
| `t_rel_s` | float | ja | Sekunden seit `race_start_iso` (positiv = nach Start) — Hauptfeld für Video-Cut |
| `t_iso` | str | nein | Absoluter Zeitstempel (UTC), redundant zu `t_rel_s` aber praktisch fürs Debuggen |
| `event_type` | str | ja | aus dem festen Vokabular unten |
| `intensity` | float | ja | 0.0 – 1.0, normalisiert pro `event_type`. Höher = dramatischer |
| `horses_involved` | list[int] | ja | `horse_id` aus `runner.csv`. Reihenfolge: prominenteste zuerst |
| `clip_window_s` | [float, float] | nein | Vorschlag für Clip-Schnitt relativ zu `t_rel_s` (z.B. `[-5.0, 3.0]` = 5s vor bis 3s nach Event). Default falls fehlend: `[-3.0, 2.0]` |
| `details` | object | nein | Event-spezifische Zusatzinfos (siehe Vokabular). Frei erweiterbar |

### Pflicht-Anker `horses_involved`

Ohne `horses_involved` kann der Merger die Backstory nicht ranflanschen — jeder
Event braucht mindestens eine `horse_id`, sonst wird er auf Layer 3 zu einem
generischen "irgendwas passierte" und ist für Caption-Generierung nutzlos.

`horse_id`s, die nicht im Top-3+Notable-Slice der Backstory sind, werden vom
Merger aus `runner.csv` mit minimalem Kontext (name, odds, finish_position)
ergänzt und mit `in_backstory=false` markiert.

## Event-Vokabular

| `event_type` | Auslöser | `horses_involved` Bedeutung | Typische `details` |
|---|---|---|---|
| `start_explosion` | Mittlere ΔV im Feld bei Rennstart > Schwelle | alle Pferde mit Spike, sortiert nach ΔV | `{"avg_dv_ms": 4.2}` |
| `lead_change` | Wechsel des Pferds mit min(P) | `[neuer_leader, alter_leader]` | `{"new_leader_id": ..., "prev_leader_id": ...}` |
| `accel_spike` | Einzelnes Pferd ΔV > 3 m/s in 1s | das Pferd | `{"dv_ms": 4.1}` |
| `gap_close` | Chaser holt > 3m in 2s auf | `[chaser, leader]` | `{"closed_m": 3.7}` |
| `final_chase` | Stärkstes gap_close in den letzten 200m | `[chaser, leader]` | `{"closed_m": 5.2, "remaining_m": 180}` |
| `photo_finish` | Top-Pferde innerhalb < 1m / dieselbe Sekunde am Ziel | alle beteiligten Pferde | `{"min_gap_m": 0.4, "leaders": [...]}` |
| `field_bunching` | `field_spread` (max(P)−min(P)) unter Schwelle | Top-3 oder Top-4 des Feldes | `{"spread_m": 8.5}` |
| `surprise_overtake` | Pferd mit Tendenz-Position >5 in Top-3 nach Lead-Change | das aufgestiegene Pferd | `{"tendency_pos": 8, "current_pos": 2}` |

Vokabular ist nicht abschließend — neue `event_type`s sind ok, der Merger reicht
sie unverändert durch. Aber: keine Tippfehler-Varianten (`photofinish` vs
`photo_finish`), sonst greift Layer 3 sie nicht.

## Validierung

Layer 3 (Story-Merger) prüft beim Einlesen:
- `race_id` matcht backstory.race_meta.race_id
- `events` ist sortiert nach `t_rel_s`
- `horses_involved` ist nicht leer
- alle `horse_id`s existieren in `runner.csv` für dieses race_id

Bei Verletzung: Warning loggen, Event aber durchlassen (Hackathon-Pragmatismus).
