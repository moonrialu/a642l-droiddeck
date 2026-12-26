# Turnip for the Adreno 642L

Base: [Droid-Deck/Drivers](https://github.com/Droid-Deck/Drivers) at `800fbdb`
(DD-Turnip v1.9.0 plus #66), Mesa `27.0.0-devel` (`83f308a58e`). The build system is the Droid-Deck one
(`build.sh` + `patches/series.json`); our changes are two additional patch
scripts under `patches/scripts/`.

## The problem

Upstream Mesa has no descriptor for chip id `0x06030500`. Phones with the
Snapdragon 778G/778G+ (Nothing Phone (1), Galaxy A52s, ...) report that id, and
the wildcard entry (`0xffff06030500`) maps it to the shared **a635 / A643**
descriptor, which presents itself as *Adreno 7c+ Gen 3*. Consequences:

- wrong `VkPhysicalDeviceProperties.deviceName`;
- shared a6xx_gen4 defaults with parts that have different SP counts and UBWC
  tuning;
- `VK_KHR_8bit_storage` not exposed, even though a6xx gen4 has the pieces
  needed to emulate it (`isam.v` + `R8_UINT` buffer descriptor, `ldib`/`stib`
  lowering in NIR), which DXVK 2.x asks for.

## Patch 1 — `patches/turnip/a642l_support.py`

1. Adds an exact `GPUId(chip_id=0x06030500, name="Adreno 642L")` entry and
   renames the fallback wildcard to `Adreno 642L`. The fuse-qualified entries
   (`0x00be...`, `0x0075...`, `0x0060...`, `0x00ac...`) keep their upstream
   names, so A635/A643 devices are unaffected.
2. Turns the shared `A6xxGPUInfo` into an explicit `GPUProps` and enables:

   ```python
   storage_8bit = True
   ```

   which exposes `VK_KHR_8bit_storage` and the corresponding
   `storageBuffer8BitAccess` / `uniformAndStorageBuffer8BitAccess` features.
   It can be disabled per session with `FD_DEV_FEATURES=storage_8bit=0`.
   [learn.md](learn.md#b-emular-com-descritoresinstruções-existentes) explains
   how this emulation works.
3. Leaves early preamble off (same `rcp` hazard as a660) and does not touch the
   other gen4 quirks.

The script is idempotent (checks for its own anchors and rewrites once), and it
`compile()`s the result before writing so the build fails on a bad edit.

> If the overlay/log reports `Adreno 642` (without the `L`), that is the
> **Qualcomm stock driver**, not this build. The parser in DroidDeck's
> Components screen (`gpu_model: 642`) is app-side and unrelated.

## Patch 2 — `patches/turnip/kgsl_pwr_max.py`

Stock KGSL ramps the GPU from load; nothing in Turnip requests the top power
level. Qualcomm's UMDs set a per-context power constraint instead.

This kernel (msm-5.4) has **no** `IOCTL_KGSL_DEVICE_CONSTRAINT`. The constraint
goes through `IOCTL_KGSL_SETPROPERTY` with `KGSL_PROP_PWR_CONSTRAINT` and a
`struct kgsl_device_constraint` carrying `KGSL_CONSTRAINT_PWRLEVEL` /
`KGSL_CONSTRAINT_PWR_MAX` (see `adreno_setproperty()` in the kernel).

The patch:

- sets `KGSL_CONTEXT_PWR_CONSTRAINT` on the draw context, retrying without the
  flag if the kernel refuses it;
- requests `PWR_MAX` at queue creation;
- **re-arms every 1000 submissions**, because the kernel drops the constraint
  when the context goes idle;
- keeps `TU_KGSL_PWR_MAX=0` as an escape hatch.

The re-arm is the part that matters in practice: arming once is not enough for
a long session.

## Build

Requirements used here:

| Target | Toolchain |
|---|---|
| Android | NDK 28.2.13676358, bionic, KGSL, IMapper5 marker |
| Linux | Bootlin `aarch64--glibc--stable-2024.05-1`, Ubuntu 24.04 sysroot, glibc <= 2.38, Wayland + X11 WSI, KGSL + MSM |

```bash
cd droiddeck-turnip
./build.sh            # applies patches/series.json, builds both targets
ls dist-extra/
```

The **bundle** (`*-bundle.zip`) contains the Android and Linux builds of the
same commit. Always install both from the same bundle: a mismatched pair was
the actual cause of the graphics corruption seen early in the investigation
(the app can use the Linux driver for the compositor and a different one for
the runtime).

## Validation

```
compositor renders on Adreno 642L
display driver loaded: Adreno 642L: turnip Mesa 27.0.0-devel (git-83f308a58e)
Vulkan 1.3.368
KGSL PWR_MAX constraint armed on context 6
dmabuf import ... qcom_compressed     # UBWC import works
```

No `GPU fault`, no `DEVICE_LOST` in the sessions after the matched pair was
installed.

## Pending work

1. Exercise `storage_8bit` with a workload that requires it (DXVK title or
   dEQP), or log `props.storage_8bit` at device creation.
2. Try `has_early_preamble` in an isolated build; watch for wrong `rcp`
   results.
3. Measure the real clock ceiling per speed bin/thermal state; PWR_MAX only
   removes the governor's reluctance, not the OPP table.
4. Prepare Mesa MRs for the descriptor/8-bit change and for PWR_MAX.
