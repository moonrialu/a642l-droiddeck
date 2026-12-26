# a642l-droiddeck

Custom **Turnip (Mesa Vulkan)** driver and **FEX** changes for the **Adreno 642L**
(Snapdragon 778G / 778G+), plus the investigation and fix for the CPU
bottleneck that kept *Hollow Knight* pinned to the four Cortex-A55 cores under
DroidDeck on Android.

Everything here was developed and validated on a real device:

| | |
|---|---|
| Device | Nothing Phone (1), model A063 |
| SoC | Qualcomm SM7325 (Snapdragon 778G+) |
| CPU | 4x Cortex-A55 (cpu0-3) + 3x Cortex-A78 (cpu4-6) + 1x Cortex-A78 prime (cpu7) |
| GPU | Adreno 642L, 2 CCUs, 512 ALUs, chip id `0x06030500` (a6xx gen4) |
| RAM | 8 GB, unified memory (no dedicated VRAM) |
| OS | Android 15 |
| Runtime | DroidDeck 0.7.1 (`com.antutu.benchmark.full`), ARM64EC Wine + FEX DLLs, Proton 11-12.8 |
| Driver stack | DD-Turnip-A642L v1.9.0-a4 built from `Droid-Deck/Drivers` `800fbdb` (post-v1.9.0), Mesa `27.0.0-devel` (`83f308a58e`) |
| FEX | `FEX-2610-116-g02e24ca` (`02e24ca5c01ed0c864466ed573db347336f70170`) |

## Results at a glance

| Item | Before | After |
|---|---|---|
| GPU name reported by Turnip | `Adreno 7c+ Gen 3` (shared a635 descriptor) | **`Adreno 642L`** |
| `VK_KHR_8bit_storage` | not exposed | **exposed** (emulated, opt-out) |
| GPU frequency hint | governor only | **PWR_MAX constraint armed** per context |
| Hollow Knight affinity | `Cpus_allowed_list: 0-3` (A55 only) | **`4-6`** (A78 cluster) |
| Hollow Knight at splash | ~? (stuttering) | **~76 fps** (DXVK HUD) |

Known regression: launching the game **from the DroidDeck app** (not the
desktop) still produces `0-3`, because the app rewrites
`game-environment.json` at session start. See
[docs/cpu-pinning.md](docs/cpu-pinning.md#the-app-launch-path-still-returns-to-0-3).

## Repository layout

```
patches/turnip/     Mesa patch scripts (a642l_support.py, kgsl_pwr_max.py)
patches/fex/        FEX affinity patches (Linux + Windows ARM64EC DLL)
tools/libaff/       sched_setaffinity LD_PRELOAD hook (source)
tools/device/       scripts used on-device to inspect/patch the runtime
tools/package/      .wcp packager for DroidDeck FEX components
dist/               built artifacts (see dist/SHA256SUMS)
docs/               detailed write-ups and evidence
```

Detailed documents:

- [docs/learn.md](docs/learn.md) — beginner-friendly primer: Turnip, Mesa on ARM, performance evolution and feature emulation.
- [docs/turnip.md](docs/turnip.md) — what was changed in Mesa, how it was built, how it was validated.
- [docs/fex-affinity.md](docs/fex-affinity.md) — pinning FEX guest threads, Linux and Windows builds.
- [docs/cpu-pinning.md](docs/cpu-pinning.md) — why the game ran on the A55 cores and how it was moved.
- [docs/jit-tuning.md](docs/jit-tuning.md) — FEX JIT cost model, options and code-level proposals.
- [docs/hardware-limits.md](docs/hardware-limits.md) — what the 642L cannot do in hardware.

## Artifacts

| File | Contents |
|---|---|
| `dist/DD-Turnip-A642L-v1.9.0-a4-bundle.zip` | **Android + Linux Turnip pair**, latest (recommended: a1 + 8-bit storage vectorization, robust-safe) |
| `dist/DD-Turnip-A642L-v1.9.0-a4.zip` | Android-only (AdrenoTools) build, latest |
| `dist/DD-Turnip-A642L-v1.9.0-a3-bundle.zip` | superseded: a3 vectorization without the partial-range robust guard (do not use) |
| `dist/DD-Turnip-A642L-v1.9.0-a3.zip` | superseded Android-only build |
| `dist/DD-Turnip-A642L-v1.9.0-a5-bundle.zip` | experimental "not recommended" fixes (tested: slower, do not use) |
| `dist/DD-Turnip-A642L-v1.9.0-a5.zip` | Android-only experimental a5 build |
| `dist/DD-Turnip-A642L-v1.9.0-a1-bundle.zip` | previous Android + Linux pair (before 8-bit optimization) |
| `dist/DD-Turnip-A642L-v1.9.0-a1.zip` | previous Android-only build |
| `dist/DD-Turnip-A642L-v1.9.0-a2-bundle.zip` | Experimental (tested: no gain over a1 on 642L; do not use) |
| `dist/DD-Turnip-A642L-v1.9.0-a2.zip` | Android-only experimental build |
| `dist/DD-Turnip-A642L-v0.10.1-a2-bundle.zip` | previous Android + Linux pair |
| `dist/DD-Turnip-A642L-v0.10.0-a1-bundle.zip` | earlier Android + Linux pair |
| `dist/DD-Turnip-A642L-v0.10.0-a1.zip` | earlier Android-only build |
| `dist/FEXCore-dd2611-clean.wcp` | FEX 02e24ca, no affinity change (control) |
| `dist/FEXCore-dd2611-aff.wcp` | FEX + affinity patch, first iteration |
| `dist/FEXCore-dd2611-aff2.wcp` | `getenv`-based mask, no main-thread pin |
| `dist/FEXCore-dd2611-aff3.wcp` | `getenv`-based mask + main-thread pin (current) |
| `dist/FEXCore-2611-aff-win.wcp` | earlier Windows DLL build |
| `dist/fex-aarch64-affinity{,-big}` | Linux aarch64 FEX binaries with `FEX_AFFINITY` |
| `dist/libaff.so` | compiled `sched_setaffinity` hook |
| `dist/SHA256SUMS` | checksums for every artifact |

All files are below GitHub's 100 MB limit, so the repository needs no Git LFS.

## Experimental a2 (worth-testing fixes from newer chips)

Two chip-gated fixes from the A8xx/A850 set were extended to chip `0x06030500` in the `a2` build, both under `patches/turnip/`:

- `a642l_cs_linear_subgroups.py` — forces linear compute dispatch when a compute shader uses `ballot`/`elect`/`shuffle`/`scan`, so fiber order matches `subgroupInvocationID`. Correctness candidate; may cost compute performance.
- `a642l_a2_alpha.py` — enables the A8XX `A2B10G10R10_UNORM` alpha-precision workaround on the 642L under KGSL. The kernel does not set the TPL1 ECO bits on A8XX; if the a6xx converter is exact this rescale is unnecessary and could introduce error.

Suggested check on the device with Vulkan CTS/dEQP (compare a1 vs a2):

```bash
# subgroups (ballot/elect/shuffle/scan) in compute
deqp-vk --deqp-caselist-file=... 'dEQP-VK.subgroups.*'          # or am instrument / CTS
# A2B10G10R10 alpha
dEQP-VK.pipeline.*  /  dEQP-VK.image.*  (10_10_10_2 tests)
```

Keep a2 only for the groups where a1 fails and a2 passes; otherwise stay on a1.

### Result on the device (Nothing Phone (1), Adreno 642L, Android 15)

Tested with a small Vulkan program (compute subgroup invariants + A2B10G10R10 texelFetch) on `a1` and `a2`; both produce **identical, correct** results:

- Subgroups (workgroup 8x8 and 16x16, subgroup size 128): `subgroupInvocationID` consistent with `ballot`, one `subgroupElect` per subgroup, `subgroupBroadcast`/`subgroupShuffleXor` correct.
- `A2B10G10R10_UNORM` alpha: returns exact `0x3eaaaaab` (1/3) and `0x3f2aaaab` (2/3); `int(alpha * 3.0)` is 1 and 2 on `a1` already.

Conclusion: neither workaround is needed on the 642L; **stay on `a1`**.

## 8-bit storage optimization (a3)

`patches/turnip/a642l_8bit_vectorize.py` speeds up the emulated `VK_KHR_8bit_storage` path. Before, each byte SSBO load/store was a scalar `ldib`/`stib` through the dedicated R8_UINT descriptor. Now adjacent byte accesses with a 4-byte aligned base are vectorized in NIR and lowered to a single 16/32-bit access plus `unpack`/`pack` (3-byte groups use 16+8 so nothing is over-fetched). Unaligned bases keep the scalar path; correctness is unchanged.

On the Nothing Phone (1), 200 dispatches of 1 MiB copy-style compute (`8bit` byte loads/stores vs equivalent 32-bit):

| Build | 8-bit | 32-bit | Overhead |
|---|---|---|---|
| a1 (scalar) | 68.4 ms | 20.8 ms | ~3.3× |
| a3 (vectorized, ungarded) | 21.9 ms | 21.1 ms | ~1.04× |
| **a4 (vectorized, robust-safe)** | **21.5–23.5 ms** | **17.8–20.3 ms** | **~1.05–1.2×** |

The widened access is guarded by `get_ssbo_size`: if the descriptor range does not cover the whole 16/32-bit word, the shader falls back to per-byte loads/stores. Verified on device with buffers of range 1..8 bytes (loads/stores at offsets 0 and 4): a4 matches a1 byte-for-byte under `robustBufferAccess`, including partial words. Edge cases (aligned 4-byte, unaligned shifts 1 and 2, 2-byte and 3-byte groups) also pass (`bad=0`).

## Experimental a5 (the "not recommended" fixes — tested and discarded)

`a5` extends the chip-gated A850/A830 workarounds to `0x06030500` purely to measure them on the 642L. All outputs were bit-identical to `a4`; every one cost performance, so none is recommended:

| Fix | Test | Result on 642L |
|---|---|---|
| `a642l_tex_query_half.py` | `textureSize` / `textureQueryLevels` loop (200×256 dispatches) | correct; 156.9 ms vs 148.6 ms on a4 (~+5.6%) |
| `a642l_delay_quirk.py` | `dotEXT(uvec4)` (`dp4acc`) + dynamically indexed array (`mova`) | hashes identical to a4; dots 5.44 vs 4.99 ms (+9%), mova 66.83 vs 62.61 ms (+6.7%) |
| `a642l_indexed_split.py` | 30 000-index draw, slice enabled via `TU_DIAGNOSTIC_SPLIT_INDEXED=1` (log confirmed `enabled, chunk=6144`) | hash identical; 0.289 ms (chunk 6144) / 0.309 ms (default 1536) vs 0.272 ms off (~+6–14%) |
| A850 draw params workaround | direct, indirect indexed, multi-draw `gl_DrawID`, indirect non-indexed | **not ported**: a4 already returns baseVertex/baseInstance/drawID correctly in all cases |

Artifacts are kept for reproducibility only; **stay on a4**. The scripts are in `patches/turnip/` (branch `a642l-exp-notrec` in `droiddeck-turnip`).

## On-device validation (v1.9.0-a1 vs previous 0.10.1-a2)

Measured on the Nothing Phone (1) with a small Vulkan harness (compute/8-bit/memory probes, same binary against both drivers):

| Check | 0.10.1-a2 (old) | 1.9.0-a1 (new) | Result |
|---|---|---|---|
| Device name / Vulkan API | `Adreno 642L` / 1.3.368 | `Turnip Adreno 642L` / 1.3.370 | expected |
| Memory types (device-local) | 3 (3) | 4 (4) | new device-local-only type |
| `VK_EXT_memory_budget` heap budget | 2274 MiB | 1453 MiB | new base keeps more RAM for the system |
| 8-bit storage exposed | yes (3 features) | yes (3 features) | same; `FD_DEV_FEATURES=storage_8bit=0` hides the two SSBO features |
| 8-bit SSBO correctness (1 MiB) | OK | OK | same |
| 8-bit vs 32-bit SSBO throughput (200×1 MiB) | 80.5 ms vs 21.8 ms | 76.6 ms vs 20.7 ms (a1); **21.9 vs 21.1 ms (a3)** | a3 vectorization removes the ~3× emulation overhead |
| FMA compute throughput | 273.0 GFLOP/s | 271.9 GFLOP/s | within noise |
| `KGSL PWR_MAX` | armed (logcat) | armed (logcat) | — |
| FMA with PWR_MAX on vs off | — | 271.7 vs 271.3 GFLOP/s; burst 40.5 vs 40.6 ms | no measurable gain in synthetic compute |

Takeaway: the new base brings the memory-budget/device-local changes and keeps correctness, but in these synthetic paths it does **not** change throughput; the `PWR_MAX` ioctl arms successfully yet gives no measurable speed-up on this unit (clock ceiling/governor dominates).

## Installing on the device

### Turnip

1. Open DroidDeck → **Components → GPU drivers → Import** and pick
   `DD-Turnip-A642L-v1.9.0-a4-bundle.zip`.
2. Select **DD-Turnip A642L v1.9.0-a4** in **both** slots (display driver and
   runtime driver). Mixing this build with the stock/older runtime reproduces
   the graphics corruption that was investigated early on.
3. Start a new session and check `adb logcat` for:

   ```
   display driver loaded: Adreno 642L: turnip Mesa 27.0.0-devel (git-83f308a58e)
   KGSL PWR_MAX constraint armed on context N
   ```

If the overlay/log says `Adreno 642` (Qualcomm stock) or `Adreno 7c+ Gen 3`
(old Turnip), the custom driver is not the active one.

### FEX

1. Import `dist/FEXCore-dd2611-aff3.wcp` in DroidDeck → **Components → FEX**.
2. Select it as the preset. It targets `${proton}/files/lib/wine/...` and
   replaces `libarm64ecfex.dll` / `libwow64fex.dll` with the affinity build.
3. Set `FEX_AFFINITY` in `~/.config/droiddeck/game-environment.json`:

   ```json
   { "shared": { "FEX_AFFINITY": "0xF0" } }
   ```

   `0xF0` = CPUs 4-7. If unset, the patched DLL defaults to `0xF0`; set it to
   an empty string to restore the stock scheduler behaviour.

### CPU pinning (desktop launch path)

```bash
python3 tools/device/set_preload.py    # BL_PIN_CORES=0, BL_GAME_CPUS=4-7, BL_CLIENT_CPUS=4-7, LD_PRELOAD=libaff.so
python3 tools/device/set_aff.py        # FEX_AFFINITY=0xF0
python3 tools/device/remove_preload.py # revert
```

The scripts expect the Android runtime paths used by DroidDeck 0.7.1, i.e.
`/root/.config/droiddeck/game-environment.json` and the device-side hook at
`/storage/emulated/0/Download/libaff.so`.

## Evidence collected on-device

Driver:

```
compositor renders on Adreno 642L
display driver loaded: Adreno 642L: turnip Mesa 27.0.0-devel (git-83f308a58e)
Vulkan 1.3.368
KGSL PWR_MAX constraint armed on context 6
dmabuf import ... qcom_compressed        # UBWC
```

CPU confinement, before the fix:

```
Cpus_allowed_list: 0-3
/cgroup ... /top-app                      # cpuset allows 0-7
oom_score_adj: 0
```

Per-core busy time from `/proc/stat` with the game on the A78 cluster:

| CPU | Busy | Cluster |
|---|---|---|
| cpu0-3 | 66-69% | A55 (Steam, compositor) |
| cpu4-6 | 78-79% | A78 — game |
| cpu7 | 29.5% | A78 prime |

## Open issues

1. **App launch path resets affinity to 0-3.** The desktop path honours
   `BL_GAME_CPUS=4-7`; the Gaming Mode launch rewrites
   `game-environment.json`. A wrapper at `/usr/bin/taskset` logs and rewrites
   `0-3 → 4-7`, but the observed mask is applied by something else. The
   `libaff.so` hook was built to identify that caller (it never produced a log
   because the game did not reach Wine during that test). Next step: run the
   game with the hook active and read `.../files/aff.log`.
2. **`storage_8bit` is exposed but not yet exercised** by a workload that
   depends on it. A one-line `mesa_logi("storage_8bit=%d", ...)` at device
   creation would confirm it, or a DXVK title that requires the extension.
3. **`has_early_preamble`** is still off (known `rcp` hazard on a660); worth
   an isolated experiment.
4. **GPU clock ceiling**: PWR_MAX arms, but the real OPP depends on speed bin
   and thermals (450/550/608 MHz across bins; this unit sits at 450-550).
5. **Upstreaming**: both Turnip patches are candidates for Mesa MRs.

## License and credits

Our additions are MIT-licensed (see `LICENSE`). The driver patches apply to
[Mesa](https://gitlab.freedesktop.org/mesa/mesa) and the FEX patches to
[FEX-Emu](https://github.com/FEX-Emu/FEX), both MIT; Turnip packaging follows
[Droid-Deck/Drivers](https://github.com/Droid-Deck/Drivers). See
`THIRD_PARTY.md`.
