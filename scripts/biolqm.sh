#!/bin/bash
which gtime >/dev/null 2>&1 && TIME="gtime" || TIME="/usr/bin/time"
# Get the directory of the current script
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FILE=$1
BOUND=$2

cd "$SCRIPT_DIR/../boolnet_random_walk" || exit

OUT=$($TIME uv run aeon "$FILE" "$BOUND"  2>&1 1>/dev/null)

echo -n "aeon,$(basename $FILE .bnet),"
echo -n "$OUT" | grep "count" | awk -F= '{print $2}' | tr -d ')\n'
echo -n ","
echo -n "$OUT" | grep "elapsed" | awk '{print $3}' | sed 's/elapsed//g'