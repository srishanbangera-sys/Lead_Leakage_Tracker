#!/usr/bin/env bash
# Start a private, local Relay session on Linux.
set -eu
cd "$(dirname "$0")"
if [ ! -x .relay-env/bin/python ]; then
    python3 -m venv .relay-env
fi
.relay-env/bin/python -m pip install --disable-pip-version-check -q -r requirements-sheets.txt
exec .relay-env/bin/python connect.py "$@"
