#!/usr/bin/env python3
"""Adreno 642L (Snapdragon 778G / 778G+) support.

The 642L reports chip id 0x06030500, which upstream Mesa only maps through
the a635 / a643 ("Adreno 7c+ Gen 3") descriptor.  That descriptor is shared
with parts that have a different SP count and different UBWC tuning, so the
642L ends up with a name it does not have and with a6xx_gen4 defaults that
leave features on the table.

This patch:
  * gives the 0x06030500 family a 642L descriptor (the wildcard entry, which
    is what phones report when the fuse id is zero, is named too),
  * enables 8-bit storage on the family.  a6xx gen4 has isam.v (needed for the
    R8_UINT buffer descriptor) and the NIR lowering handles byte loads/stores
    through ldib/stib, so VK_KHR_8bit_storage can be exposed.  This is what
    DXVK 2.x asks for; it is opt-out at runtime with
    FD_DEV_FEATURES=storage_8bit=0.
  * keeps early preamble off (same rcp hazard as a660) and leaves the rest of
    the gen4 quirks untouched.
"""

import sys
from pathlib import Path

DEVICES = Path('src/freedreno/common/freedreno_devices.py')

A635_GPU_LIST = '''add_gpus([
        # These are all speedbins/variants of A635
        GPUId(chip_id=0x00be06030500, name="Adreno 8c Gen 3"),
        GPUId(chip_id=0x007506030500, name="Adreno 7c+ Gen 3"),
        GPUId(chip_id=0x006006030500, name="Adreno 7c+ Gen 3 Lite"),
        GPUId(chip_id=0x00ac06030500, name="FD643"), # e.g. QCM6490, Fairphone 5
        # fallback wildcard entry should be last:
        GPUId(chip_id=0xffff06030500, name="Adreno 7c+ Gen 3"),
'''

A642L_GPU_LIST = '''add_gpus([
        # These are all speedbins/variants of the A635 / A643 / A642L family.
        # Snapdragon 778G/778G+ phones (Nothing Phone (1), Galaxy A52s, ...)
        # report 0x06030500 with no fuse id, so the exact entry and the
        # wildcard both name it Adreno 642L.
        GPUId(chip_id=0x06030500, name="Adreno 642L"),
        GPUId(chip_id=0x00be06030500, name="Adreno 8c Gen 3"),
        GPUId(chip_id=0x007506030500, name="Adreno 7c+ Gen 3"),
        GPUId(chip_id=0x006006030500, name="Adreno 7c+ Gen 3 Lite"),
        GPUId(chip_id=0x00ac06030500, name="FD643"), # e.g. QCM6490, Fairphone 5
        # fallback wildcard entry should be last:
        GPUId(chip_id=0xffff06030500, name="Adreno 642L"),
'''

# The A635/A643/A642L group uses a6xx_gen4 with no extra GPUProps.  Turn it
# into an explicit GPUProps so the 8-bit storage opt-in is visible and can be
# overridden by FD_DEV_FEATURES.
OLD_INFO = '''    ], A6xxGPUInfo(
        CHIP.A6XX,
        [a6xx_base, a6xx_gen4],
        num_ccu = 2,
        tile_align_w = 32,
        tile_align_h = 16,
        tile_max_w = 1024,
        tile_max_h = 1024,
        num_vsc_pipes = 32,
        cs_shared_mem_size = 32 * 1024,
        wave_granularity = 2,
        fibers_per_sp = 128 * 2 * 16,
        highest_bank_bit = 14,
'''

NEW_INFO = '''    ], A6xxGPUInfo(
        CHIP.A6XX,
        [a6xx_base, a6xx_gen4, GPUProps(
            # Adreno 642L: byte-addressable SSBO through the R8_UINT buffer
            # descriptor and isam.v.  Override with
            # FD_DEV_FEATURES=storage_8bit=0 if a title misrenders.
            storage_8bit = True,
        )],
        num_ccu = 2,
        tile_align_w = 32,
        tile_align_h = 16,
        tile_max_w = 1024,
        tile_max_h = 1024,
        num_vsc_pipes = 32,
        cs_shared_mem_size = 32 * 1024,
        wave_granularity = 2,
        fibers_per_sp = 128 * 2 * 16,
        highest_bank_bit = 14,
'''


def main():
    text = DEVICES.read_text()

    if A642L_GPU_LIST not in text:
        if A635_GPU_LIST not in text:
            sys.exit(f'{DEVICES}: A635/A643 GPU list anchor missing')
        text = text.replace(A635_GPU_LIST, A642L_GPU_LIST, 1)
        print(f'{DEVICES}: Adreno 642L names for chip_id 0x06030500')

    if NEW_INFO not in text:
        if OLD_INFO not in text:
            sys.exit(f'{DEVICES}: A635/A643 A6xxGPUInfo anchor missing')
        text = text.replace(OLD_INFO, NEW_INFO, 1)
        print(f'{DEVICES}: A642L storage_8bit')
    else:
        print(f'{DEVICES}: A642L storage_8bit already present')

    compile(text, str(DEVICES), 'exec')
    DEVICES.write_text(text)


if __name__ == '__main__':
    main()
