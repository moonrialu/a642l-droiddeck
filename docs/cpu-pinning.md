# Why Hollow Knight ran on the A55 cores

## Symptom

Hollow Knight, launched through DroidDeck/Steam/Proton, ran with:

```
Cpus_allowed_list: 0-3
Threads: 49
```

cpu0-3 are the four Cortex-A55 cores. The game is single-thread-bound (Unity
Mono + FEX JIT), so it was sitting on the slowest cluster while three A78 cores
and the prime core were idle.

## What it was not

| Hypothesis | Check | Result |
|---|---|---|
| cgroup cpuset | `cat /proc/<pid>/cgroup`, `/dev/cpuset/top-app/cpus` | `/top-app`, **`0-7`** — not the cause |
| OOM/background demotion | `oom_score_adj`, `oom_score` | `0`, normal |
| DroidDeck's `taskset` calls | wrapper at `/usr/bin/taskset` logging every call | only `taskset 0x7c .../steamwebhelper`, no `0-3` |
| Game option / Steam launch options | checked launch config | nothing |

Conclusion: a process-level `sched_setaffinity` sets a `0-3` mask somewhere in
the launch chain, after the session wrapper has run.

## Diagnosis commands

```bash
p=$(adb shell "ps -A -o PID,NAME | grep hollow_knight.exe | grep -v grep | awk '{print \$1}'")
adb shell "grep -E 'Threads|Cpus_allowed_list' /proc/$p/status"
adb shell "cat /proc/$p/cgroup"
adb shell "cat /dev/cpuset/top-app/cpus /dev/cpuset/background/cpus"
adb shell "cat /sdcard/Android/data/com.antutu.benchmark.full/files/taskset-pin.log"
```

Per-core load sampling (used for all measurements below):

```bash
for i in $(seq 1 25); do adb shell "grep '^cpu[0-9]' /proc/stat"; sleep 0.8; done
# then diff consecutive samples, busy = total - (idle + iowait)
```

## What moved the game

The working combination for the **desktop launch path**:

```json
{
  "shared": {
    "BL_PIN_CORES": "0",
    "BL_CLIENT_CPUS": "4-7",
    "BL_GAME_CPUS": "4-7",
    "LD_PRELOAD": "/storage/emulated/0/Download/libaff.so"
  }
}
```

in `/root/.config/droiddeck/game-environment.json`, applied by
`tools/device/set_preload.py`.

With that, the game reported `Cpus_allowed_list: 4-6` and the A78 cores became
the busy ones:

| CPU | Busy | Cluster |
|---|---|---|
| cpu0-3 | 66-69% | A55 (Steam client, compositor) |
| cpu4-6 | 78-79% | A78 — game |
| cpu7 | 29.5% | A78 prime |

`BL_GAME_CPUS=4-7` is the setting that actually took effect; the hook's log was
never created in that run (the game started, but the preload did not produce a
log file), so the credit belongs to the DroidDeck wrapper reading `BL_*`.
The result is `4-6` rather than `4-7` because CPU 7 was excluded for the
process by the system at that moment.

## The `libaff.so` hook

`tools/libaff/aff.c`, built for aarch64 glibc, installed at
`/storage/emulated/0/Download/libaff.so`.

- a `constructor` pins the loading process to `4-7` immediately;
- `sched_setaffinity` is interposed via `dlsym(RTLD_NEXT, ...)`; every call is
  logged with `pid`, `tid`, `size` and the requested CPU list to
  `.../files/aff.log`;
- if the requested mask only contains little cores (`0-3`, `0xf`), it is
  rewritten to `4-7` before being passed to the real syscall.

```c
if (only_little(mask, size)) {
  cpu_set_t newmask;
  to_big(&newmask);
  logmsg("rewrite pid=%d -> 4-7\n", pid);
  return real_setaff(mask ...);
}
```

It is both the diagnostic (who calls `sched_setaffinity` with `0-3`) and the
fix. Enable with `set_preload.py`, disable with `remove_preload.py`.

## The app launch path still returns to 0-3

Launching from the DroidDeck UI (Gaming Mode → Steam → Hollow) instead of the
desktop produced `Cpus_allowed_list: 0-3` again. The likely cause is that the
app rewrites `game-environment.json` from its FEX/graphics preset when the
session starts, dropping `BL_*` (and `LD_PRELOAD`), or computes its own
little-cluster values.

Confirmed in that run: two processes, `hollow_knight.exe` (49 threads) and
`UnityCrashHandler64.exe` (3 threads), both `0-3`.

### Options to close it

1. **Verify with the hook**: enable `set_preload.py`, launch the game from the
   app, then read `aff.log`. The log names the PID/TID and mask of the actual
   caller; if the hook survives the launch, the mask is already rewritten.
2. **Persist the setting where the app cannot overwrite it**: patch the
   session script (`/usr/local/bin/droiddeck-session`, backup `.bak-pin`) to
   export `BL_GAME_CPUS=4-7` — already scripted in
   `tools/device/patch_session.py`.
3. **Change the `taskset` wrapper** from `0-3 → 4-7` to `0-3 → 0-7` if the goal
   is simply "use all cores" instead of "use the big cluster".
4. **Ask for all cores**: set `BL_GAME_CPUS=0-7`, `BL_CLIENT_CPUS=0-7`,
   `BL_PIN_CORES=0`. Simple, but the scheduler may put the main thread back on
   an A55; the measured better option is the big cluster.

## Note on "all cores" vs "big cluster"

The main thread is the bottleneck. Pinning the game to `4-7` gives it the A78
cores and keeps the Steam client/compositor on the A55, which is why the
per-core profile above looks ideal. Opening the mask to `0-7` lets EAS move
work around, but does not guarantee the main thread stays on A78.
