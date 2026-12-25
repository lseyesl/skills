#!/usr/bin/env bash
# ./run.sh script.py arguments...   (see run.py)
here="$(cd "$(dirname "$0")" && pwd)"
home="${DOLLKIT_HOME:-$HOME/.cache/dollkit}"
if [ ! -f "$home/python.txt" ]; then echo "dollkit is not set up yet: run $here/setup.sh first"; exit 1; fi
exec "$(cat "$home/python.txt")" "$here/run.py" "$@"
