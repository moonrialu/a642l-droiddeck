#!/usr/bin/env python3
"""Adreno 642L: extend the A850 16-bit texture-query destination workaround.

apply_a850_tex_query_half.py is gated on chip 0x44051431.  Also enable it on
the Adreno 642L (0x06030500) so correctness and cost can be measured there.
Experimental.
"""

import sys
from pathlib import Path

from mesa_edit import replace

NIR = 'src/freedreno/ir3/ir3_compiler_nir.c'
OLD = '''   return ctx->compiler->dev_id->chip_id == UINT64_C(0x44051431) &&
          type_size(type) == 32;
'''
NEW = '''   return (ctx->compiler->dev_id->chip_id == UINT64_C(0x44051431) ||
           ctx->compiler->dev_id->chip_id == UINT64_C(0x06030500)) &&
          type_size(type) == 32;
'''


def main():
    replace(NIR, OLD, NEW, 'A642L tex query half-dst')
    print('a642l_tex_query_half: done')


if __name__ == '__main__':
    main()
