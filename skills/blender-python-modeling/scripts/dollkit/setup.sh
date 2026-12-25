#!/usr/bin/env bash
# Sets the toolkit up on macOS, Linux or Git Bash.   ./setup.sh [--blender /path/to/blender] [--use-bpy]
# Nothing is installed into your system: packages go to $DOLLKIT_HOME (default ~/.cache/dollkit).
set -e
here="$(cd "$(dirname "$0")" && pwd)"
py=""
for p in "$DOLLKIT_PYTHON" python3 python; do
  if [ -n "$p" ] && "$p" -c 'import sys; sys.exit(sys.version_info < (3, 10))' >/dev/null 2>&1; then py="$p"; break; fi
done
if [ -z "$py" ]; then echo "Python 3.10 or newer is needed (set DOLLKIT_PYTHON to its path; the one inside Blender works too)"; exit 1; fi
exec "$py" "$here/bootstrap.py" "$@"
