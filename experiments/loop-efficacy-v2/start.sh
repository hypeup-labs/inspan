#!/bin/bash
# Start both arms in the background: experiments/loop-efficacy-v2/start.sh [EXP_DIR]
# Creates EXP_DIR/.venv with this checkout's inspan, then runs baseline and inspan in parallel under caffeinate.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../.." && pwd)
EXP=${1:-$HOME/inspan-loop-exp-v2}
mkdir -p "$EXP"
if [ ! -x "$EXP/.venv/bin/inspan" ]; then
  python3 -m venv "$EXP/.venv"
  "$EXP/.venv/bin/pip" install -q -e "$REPO"
fi
PY="$EXP/.venv/bin/python"
KEEP=""
command -v caffeinate >/dev/null && KEEP="caffeinate -i"
for ARM in baseline inspan; do
  nohup $KEEP "$PY" "$HERE/run.py" --arm "$ARM" --exp "$EXP" --inspan-bin "$EXP/.venv/bin" "${@:2}" >> "$EXP/$ARM.log" 2>&1 &
  echo "$ARM pid $!" | tee -a "$EXP/pids.txt"
done
