#!/bin/bash
# /usr/bin/taskset replacement used while diagnosing the DroidDeck launch path.
# Rewrites little-cluster masks (0-3 / 0xf) to the big cluster and logs every call.
LOG=/storage/emulated/0/Android/data/com.antutu.benchmark.full/files/taskset-pin.log
args=()
for a in "$@"; do
  case "$a" in
    0-3|0,1,2,3|0x0f|0xf|15) a=4-7 ;;
  esac
  args+=("$a")
done
echo "$(date -Is) $$ taskset $* -> ${args[*]}" >> "$LOG" 2>/dev/null
exec /usr/bin/taskset.real "${args[@]}"
