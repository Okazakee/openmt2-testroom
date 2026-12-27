#!/usr/bin/env bash
# E06 serverless testroom runner: thin wrapper around e06_testroom.py.
#   run_testroom.sh [run|accept] [scenario ...]
set -eu
exec python3 "$(dirname "$0")/e06_testroom.py" "${@:-run}"
