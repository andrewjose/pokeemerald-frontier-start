#!/usr/bin/env bash
# Prepares the offline regression suite. Run once, with network; safe to interrupt and to run again.
#
#   bash tools/regress/setup.sh [--no-apt] [--clean-rom PATH] [--jobs N]
#
# --clean-rom: your own Emerald (US) ROM. Only the tests of saves from the released v1.46 need it.
# Everything it makes is under build/regress/ (ignored by git), but for the two ROMs in the repo's root.
set -euo pipefail
cd "$(dirname "$0")/../.."
APT=1 CLEAN= JOBS=$(nproc)
while [ $# -gt 0 ]; do
    case $1 in
        --no-apt) APT= ;;
        --clean-rom) CLEAN=${2:?--clean-rom needs a path}; shift ;;
        --jobs) JOBS=${2:?--jobs needs a number}; shift
            [[ $JOBS =~ ^[1-9][0-9]*$ ]] || { echo "setup: --jobs $JOBS: a number from 1 up is needed"; exit 2; } ;;
        *) sed -n '2,8p' "$0"; exit 2 ;;
    esac
    shift
done
case $PWD in *[[:space:]]*)
    echo "setup: the path of this clone has a space in it ($PWD), which the emulator's commands can't carry. Move or clone it to another folder."; exit 2 ;;
esac
BUILD=build/regress
mkdir -p $BUILD/roms
case $PWD in /mnt/*) echo "Note: this clone is on a Windows drive, which is slow from WSL. ~/ is much faster." ;; esac

# 1. Packages
PACKAGES="build-essential git cmake libpng-dev gcc-arm-none-eabi binutils-arm-none-eabi libnewlib-arm-none-eabi python3 patch"
if [ -n "$CLEAN" ]; then PACKAGES="$PACKAGES curl ca-certificates"; fi
if [ -n "$APT" ]; then
    missing=$(for p in $PACKAGES; do dpkg -s "$p" >/dev/null 2>&1 || echo "$p"; done)
    if [ -n "$missing" ]; then
        SUDO=$([ "$(id -u)" = 0 ] || echo sudo)
        $SUDO apt-get update -qq
        # shellcheck disable=SC2086
        $SUDO apt-get install -y -qq $missing
    fi
fi
for tool in cmake arm-none-eabi-gcc arm-none-eabi-nm make cc python3 patch ${CLEAN:+curl}; do
    command -v $tool >/dev/null || { echo "setup: $tool is missing (run without --no-apt)"; exit 1; }
done
python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' || { echo "setup: Python 3.11 or newer is needed"; exit 1; }
version=$(arm-none-eabi-gcc -dumpversion)
[ "$version" = 13.2.1 ] || echo "Note: arm-none-eabi-gcc is $version, releases are built with 13.2.1: the ROM's bytes will differ"
if dpkg -s libmgba-dev >/dev/null 2>&1; then echo "Note: libmgba-dev is installed; the suite doesn't use it"; fi

# 7 and 8, the parts that need the network (missing ones only make their tests SKIP)
if ! git rev-parse -q --verify refs/tags/v1.48 >/dev/null; then
    DEPTH=$([ "$(git rev-parse --is-shallow-repository)" = true ] && echo --depth=1 || true)  # in a whole clone, a depth would cut off the history it has
    git fetch -q $DEPTH origin tag v1.48 || echo "Note: tag v1.48 can't be fetched"
fi
if [ -n "$CLEAN" ] && [ ! -s $BUILD/roms/v1.46.bps ]; then
    url=https://github.com/andrewjose/pokeemerald-frontier-start/releases/download/v1.46/pokeemerald-frontier-start-v1.46.bps
    if curl -fsSL -o $BUILD/roms/v1.46.bps.tmp "$url"; then mv $BUILD/roms/v1.46.bps.tmp $BUILD/roms/v1.46.bps
    else echo "Note: the v1.46 patch can't be downloaded"; fi
fi

# 2 to 9, with no network
exec python3 -B tools/regress/lib/prepare.py --jobs "$JOBS" ${CLEAN:+--clean-rom "$CLEAN"}
