#!/usr/bin/env bash
# Runs the regression suite, offline. `run.sh --help` lists the options; README.md explains the output.
#
#   bash tools/regress/run.sh                    everything
#   bash tools/regress/run.sh --tier quick       what a release must not ship without, and the cheap rest
#   bash tools/regress/run.sh --only NG,OPT-07   some tests
#
# What passed before with the same ROM, tests and tools isn't run again: an interrupted run continues.
set -euo pipefail
cd "$(dirname "$0")/../.."
if [ -z "${REGRESS_INSIDE:-}" ]; then
    export REGRESS_INSIDE=1
    # No network from here on, the build included. Where the kernel refuses, HAR-01 says so and HAR-02 looks at the sources instead.
    if unshare -rn true 2>/dev/null; then exec unshare -rn bash tools/regress/run.sh "$@"; fi
    export REGRESS_NO_UNSHARE=1
fi
export TZ=UTC GBARUN_RTC_MS=1767225600000
exec python3 -B tools/regress/lib/main.py "$@"
