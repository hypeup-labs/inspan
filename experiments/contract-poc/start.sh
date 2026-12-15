#!/bin/bash
# Start runs in the background under caffeinate (when present).
#   experiments/contract-poc/start.sh EXP_DIR MODEL LABEL "ARMS" [run.py options...]
#   pilot: start.sh ~/contract-poc claude-haiku-5-5 haiku1 "A C" --limit 50
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
if [ $# -lt 4 ]; then
  echo "usage: $0 EXP_DIR MODEL LABEL \"A B C\" [run.py options...]" >&2
  exit 2
fi
EXP=$1 MODEL=$2 LABEL=$3 ARMS=$4
shift 4
mkdir -p "$EXP"
KEEP=""
command -v caffeinate >/dev/null && KEEP="caffeinate -i"
for ARM in $ARMS; do
  nohup $KEEP python3 "$HERE/run.py" --arm "$ARM" --exp "$EXP" --model "$MODEL" --label "$LABEL" "$@" \
    >> "$EXP/$ARM-$LABEL.log" 2>&1 &
  echo "$ARM-$LABEL pid $!" | tee -a "$EXP/pids.txt"
done
