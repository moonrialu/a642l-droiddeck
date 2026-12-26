#!/usr/bin/env python3
"""Adreno 642L: test the A8XX A2 alpha precision workaround.

tu/0005 gates the A2B10G10R10_UNORM alpha workaround on gen >= 8 with KGSL,
where the kernel does not set the TPL1 ECO bits that make the 2-bit alpha
exact thirds.  Extend it to the Adreno 642L (0x06030500) so it can be tested
against dEQP A2B10G10R10 tests.  Experimental: if the a6xx hardware converts
A2 correctly the rescale is unnecessary and can introduce error.
"""

import sys
from pathlib import Path

from mesa_edit import replace

TU_DEVICE = 'src/freedreno/vulkan/tu_device.cc'

OLD = '''   device->compiler_options.a2_alpha_fixup =
      fd_dev_gen(&device->dev_id) >= 8 && strcmp(instance->knl->name, "kgsl") == 0 &&
      instance->drirc.misc.fix_a2_alpha_precision;
'''

NEW = '''   device->compiler_options.a2_alpha_fixup =
      (fd_dev_gen(&device->dev_id) >= 8 ||
       device->dev_id.chip_id == UINT64_C(0x06030500)) &&
      strcmp(instance->knl->name, "kgsl") == 0 &&
      instance->drirc.misc.fix_a2_alpha_precision;
'''


def main():
    path = Path(TU_DEVICE)
    text = path.read_text()
    if NEW in text:
        print(f'{TU_DEVICE}: A642L A2 alpha fixup already present')
        return
    if OLD not in text:
        sys.exit(f'{TU_DEVICE}: A642L A2 alpha fixup anchor missing')
    path.write_text(text.replace(OLD, NEW, 1))
    print(f'{TU_DEVICE}: A642L A2 alpha fixup')


if __name__ == '__main__':
    main()
