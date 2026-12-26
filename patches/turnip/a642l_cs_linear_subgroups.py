#!/usr/bin/env python3
"""Adreno 642L: force linear compute dispatch for fiber-order subgroup ops.

Extends apply_a850_cs_linear_subgroups.py's chip gate (A850, 0x44051431) to
the Adreno 642L (0x06030500).  Compute shaders that use ballot/elect/shuffle/
scan assume that fiber N is work-item N; on a tiled dispatch that does not
hold.  Experimental: linear dispatch can cost some compute performance on the
642L, so validate against dEQP-VK.subgroups.* before keeping it.
"""

import sys
from pathlib import Path

from mesa_edit import replace

IR3_NIR = 'src/freedreno/ir3/ir3_nir.c'

OLD = '''      if (compiler->dev_id->chip_id == UINT64_C(0x44051431) &&
          s->info.derivative_group == DERIVATIVE_GROUP_NONE &&
'''

NEW = '''      if ((compiler->dev_id->chip_id == UINT64_C(0x44051431) ||
           compiler->dev_id->chip_id == UINT64_C(0x06030500)) &&
          s->info.derivative_group == DERIVATIVE_GROUP_NONE &&
'''


def main():
    path = Path(IR3_NIR)
    text = path.read_text()
    if NEW in text:
        print(f'{IR3_NIR}: A642L linear compute subgroups already present')
        return
    if OLD not in text:
        sys.exit(f'{IR3_NIR}: A642L linear compute subgroups anchor missing')
    path.write_text(text.replace(OLD, NEW, 1))
    print(f'{IR3_NIR}: A642L linear compute subgroups')


if __name__ == '__main__':
    main()
