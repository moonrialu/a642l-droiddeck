# Pinning FEX guest threads to the A78 cluster

FEX is a JIT: it decodes x86-64, builds IR, optimises and emits ARM64 in the
guest thread. Under DroidDeck the game does **not** run through the Linux FEX
binary — it runs through the **Windows ARM64EC/WOW64 FEX DLLs**
(`libarm64ecfex.dll`, `libwow64fex.dll`) loaded by ARM64EC Wine. Any affinity
work therefore has to be in the Windows build, not only in the Linux one.

Base commit: `02e24ca5c01ed0c864466ed573db347336f70170`
(`FEX-2610-116-g02e24ca`), the revision matching DroidDeck's
`DD-2611+51-nightly`.

## Windows DLL patch — `patches/fex/win-dll-affinity.patch`

Files: `Source/Windows/Common/Threads.cpp` and
`FEXCore/Source/Interface/Config/Config.json.in`.

Design:

- `GetAffinityMask()` reads `FEX_AFFINITY` with plain `getenv`, numeric
  ("0xF0" = CPUs 4-7), defaulting to `0xF0` when unset;
- `SetupThreadHandlers()` (called at DLL load) pins the loader thread, so
  threads created later inherit the mask;
- `WinThreadImpl::CreateThread` pins each guest thread explicitly through
  `NtSetInformationThread(Thread, ThreadAffinityMask, &Mask, sizeof(Mask))`.

The important detail is **not** using `FEX_CONFIG_OPT` there:

```cpp
DWORD_PTR GetAffinityMask() {
  const char* Env = getenv("FEX_AFFINITY");
  const char* Value = (Env && *Env) ? Env : "0xF0";
  ...
}
```

The first attempt used `FEX_CONFIG_OPT(Affinity, AFFINITY)` inside
`SetupThreadHandlers`, which runs from `DllMain`. That touches the FEX config
system and allocator before they are ready and made the game fail to launch.
Using `getenv` fixed it; the config option still exists so the value is
documented/discoverable, but the early path never evaluates it.

## Linux patch — `patches/fex/fex-affinity.patch`

For the Linux FEX binary the option is a string, evaluated in
`FEXInterpreter` main and in each guest thread entry:

| Value | Behaviour |
|---|---|
| `""` (default) | leave the scheduler alone |
| `big` | CPUs within 10% of the highest `cpu_capacity` |
| `little` | CPUs within 10% of the lowest `cpu_capacity` |
| `all` | every online CPU |
| `4-7`, `4,5,6,7` | Linux cpulist syntax, verbatim |

`big`/`little` read `/sys/devices/system/cpu/cpuN/cpu_capacity`, so the
grouping follows the real topology instead of hard-coded CPU numbers. On this
device that yields `4-7` for `big` and `0-3` for `little`.

The artifact is built as aarch64 glibc (`dist/fex-aarch64-affinity`), not for
bionic, because it is meant to run inside the DroidDeck Linux runtime.

## Building and packaging

Windows DLL build (host):

```bash
# llvm-mingw clang 21 at ~/.local/llvm-mingw, NASM 3.02 at /tmp/nasmroot
cmake -S . -B build-wow -DCMAKE_TOOLCHAIN_FILE=... -DBUILD_TESTS=OFF
cmake --build build-wow -j
```

Packaging into a DroidDeck component (`tools/package/package_generic.py`) creates
a `.wcp` of type `FEXCore-Linux` whose entries target
`${proton}/files/lib/wine/aarch64-windows/...`. DroidDeck installs it as a FEX
preset; selecting it swaps the DLLs on the next session.

Artifacts in `dist/`:

| File | Notes |
|---|---|
| `FEXCore-dd2611-clean.wcp` | unpatched control build |
| `FEXCore-dd2611-aff.wcp` | first affinity iteration |
| `FEXCore-dd2611-aff2.wcp` | `getenv` mask, no loader-thread pin |
| `FEXCore-dd2611-aff3.wcp` | `getenv` mask + loader-thread pin (works) |

## Validation

- `dd2611-clean` → Hollow Knight starts (control).
- `dd2611-aff2` → starts, affinity applied to new threads.
- `dd2611-aff3` → starts, **~76 fps at the splash** with DXVK, and the game
  process ends up in the A78 cluster when combined with the `BL_*` settings.
- The active preset was confirmed in the device log (`FEX em uso: dd2611-aff3`,
  `swapped fex dd2611-aff3 into DroidDeck-Proton 11-12.8`).

The mask seen by the kernel was `4-6`, not `4-7`: the system had CPU 7
offline/restricted for the process at that moment. The important part is that
the process left the A55 cluster.
