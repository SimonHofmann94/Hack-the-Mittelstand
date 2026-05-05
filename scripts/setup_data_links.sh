#!/usr/bin/env bash
# Verlinkt den 29.04-CSV-Snapshot auf ungestempelte Dateinamen.
#
# Hintergrund: Die Daten liegen als 'race_202604291739.csv' etc. vor.
# - src/data_index/   adressiert die gestempelten Namen direkt
# - src/story/        erwartet 'race.csv', 'runner.csv', ... (ohne Snapshot-Suffix)
# Beide finden über diese Symlinks dieselben Daten.
#
# Idempotent: kann beliebig oft laufen.

set -euo pipefail
cd "$(dirname "$0")/.."

# Symlink data/raw → Daten (falls noch nicht vorhanden)
if [ ! -e data/raw ]; then
    ln -sf "$(pwd)/Daten" data/raw
    echo "→ data/raw → Daten/"
fi

cd Daten

# 29.04-Snapshot ist die Wahrheit (deckt beide Renntage)
ln -sfn race_202604291739.csv race.csv
ln -sfn runner_202604291739.csv runner.csv
ln -sfn horse_202604291740.csv horse.csv
ln -sfn rider_202604291740.csv rider.csv
ln -sfn horse_performance_202604291740.csv horse_performance.csv

echo "→ CSV-Symlinks angelegt:"
ls -la race.csv runner.csv horse.csv rider.csv horse_performance.csv | awk '{print "   " $9 " → " $11}'
