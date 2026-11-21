# On-device scripts

All scripts assume DroidDeck 0.7.1 (`com.antutu.benchmark.full`) and run
**inside** the DroidDeck Linux desktop (Konsole), because they edit
`/root/.config/droiddeck/game-environment.json`.

| Script | Purpose |
|---|---|
| `set_aff.py` | sets `FEX_AFFINITY=0xF0` (FEX guest threads → CPUs 4-7) |
| `unset_aff.py` | removes `FEX_AFFINITY` |
| `set_bl.py` | `BL_PIN_CORES=0`, `BL_CLIENT_CPUS=4-7`, `BL_GAME_CPUS=4-7` |
| `set_preload.py` | the above + `LD_PRELOAD=/storage/emulated/0/Download/libaff.so` |
| `remove_preload.py` | removes `LD_PRELOAD` and `BL_*` |
| `patch_session.py` | backs up and patches `/usr/local/bin/droiddeck-session` to export `BL_*` |
| `patch_taskset.py` | moves the real `taskset` to `taskset.real` and installs the logging wrapper |
| `taskset-wrapper.sh` | the wrapper itself (rewrites `0-3` → `4-7`, logs every call) |

The compiled hook (`../libaff/aff.c` → `dist/libaff.so`) must be pushed to
`/storage/emulated/0/Download/libaff.so` for `set_preload.py` to work:

```bash
adb push dist/libaff.so /storage/emulated/0/Download/libaff.so
```

Log files:

- hook: `/sdcard/Android/data/com.antutu.benchmark.full/files/aff.log`
- taskset wrapper: `.../files/taskset-pin.log`
- session patch: `/sdcard/Download/droiddeck-pin.log`
