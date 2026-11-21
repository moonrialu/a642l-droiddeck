# FEX JIT: where the time goes and what can be reduced

The game is translated by FEX's JIT at runtime. Per unseen basic block:

```
cache lookup -> x86 decode -> IR -> optimisation passes (x87, DCE, const-prop, ...)
-> instruction selection + register allocation -> ARM64 encode (VIXL)
-> insert into cache -> link branches
```

All of it runs **on the guest thread**, so every new block shows up as a frame
spike. Levers fall into four groups: compile less, compile faster, reuse
compilation, and approximate semantics.

## Knobs exposed by the DD-FEX build (`02e24ca`)

Defaults as shipped:

| Option (env) | Default | Effect | Risk |
|---|---|---|---|
| `FEX_MAXINST` | `5000` | smaller blocks compile faster, smaller spikes, more dispatches | too small → lookup overhead |
| `FEX_MULTIBLOCK` | `true` | fewer dispatches, longer per-block compile | larger spikes with high `MAXINST` |
| `FEX_SMCCHECKS` | `mtrack` | page tracking on entry | `none` breaks self-modifying code (Unity/Mono JIT) |
| `FEX_TSOENABLED` | `true` | adds TSO IR to compile and execute | breaks multithreaded guests |
| `FEX_HALFBARRIERTSOENABLED` | *preset `0`* | fewer barriers | — |
| `FEX_X87REDUCEDPRECISION` | *preset `1`* | cheaper x87 | precision |
| `FEX_DYNAMICL1CACHE` | `true` | shrinks L1 when cold | more recompilation when it shrinks |
| `FEX_DISABLEL2CACHE` | `true` | L2 disabled | enabling it keeps hot blocks → less recompilation |
| `FEX_DISKCACHE` | `false` | persist compiled blocks between runs | I/O, disk space |
| `FEX_DISKCACHEVALIDATION` | `false` | skip cache validation | stale blocks if the game updates |
| `FEX_DISKCACHEMAXFILESIZE` | 1 GiB | cache size cap | — |
| `FEX_MULTIBLOCK`/`MAXINST` combined | — | main stutter lever | — |

## Combinations to test first

1. **`MAXINST=1000-2000` + `MULTIBLOCK=1`** — cuts the worst-case compile time
   (the visible stutter) while keeping dispatches low.
2. **`DYNAMICL1CACHE=0` + `DISABLEL2CACHE=0`** — stops evicting/recompiling
   blocks that are already known; helps steady state, costs RAM.
3. **`DISKCACHE=1` + `DISKCACHEPATH=C:\fexcache`** — removes almost all
   recompilation from the second launch on. Highest gain, lowest risk.
4. **`SMCCHECKS=none`** and **`TSOENABLED=0`** only as isolated experiments;
   measure, then revert. Unity/Mono will usually break without SMC tracking,
   and TSO off breaks multithreaded titles.

## The structural win: persistent disk cache

For a single-player game that spends its first minutes JIT-compiling, the disk
cache attacks exactly the "compile in real time" cost:

- first launch: same as today;
- later launches: load blocks instead of recompiling → shorter loads, fewer
  spikes.

Needs a writable path inside the Wine prefix (`FEX_DISKCACHEPATH`) and enough
space (cap at 1 GiB by default). Keep validation off for speed, on if the game
files change.

## What requires code changes

1. **Tiered JIT (most promising).**
   - T1: compile quickly, no expensive passes, start executing immediately.
   - T2: after N executions, recompile the block with full optimisation.
   This trades "compile perfectly the first time" for "run now, optimise what
   is hot", which is precisely what removes the stutter.
2. **Asynchronous/predictive compilation.** Compile successor blocks on a
   worker thread using the otherwise idle A78 cores. Requires a thread-safe
   cache and branch prediction; the largest project of the list.
3. **Per-module SMC tracking.** `mtrack` only for modules that really
   self-modify (Mono JIT), `none` for read-only code — removes validation
   overhead without breaking Unity.
4. **Adaptive passes.** Skip x87/DCE work on cold blocks, apply it only to hot
   ones.

## How to measure

- Baseline: frame time and spikes during the first 60 s, DXVK HUD or DroidDeck
  overlay.
- Per change: same scene/save, 2 minutes, record mean FPS and p95 frame time.
- Count recompilation indirectly through load time on the second run, or with
  FEX debug logging if enabled.
- Accept a change only if p95 improves without hurting mean FPS.

## Priority

1. disk cache (biggest gain, least risk);
2. `MAXINST` + multiblock tuning (spikes);
3. L1/L2 cache settings (steady state);
4. `SMCCHECKS` / `TSO` experiments per title;
5. only then tiered JIT / async compilation.

The JIT mostly affects **stutter and load time**, not peak FPS. If the game is
still confined to the A55 cores, freeing the A78 cluster remains the bigger
win — see [cpu-pinning.md](cpu-pinning.md).
