#!/usr/bin/env python3
"""Adreno 642L: extend the A850 mova / dp2acc / dp4acc delay workarounds.

Extends the 0x44051431 chip checks added by apply_a850_mova_delay.py and
apply_a850_dpacc_delay.py to 0x06030500 (Adreno 642L), for testing whether the
642L shows the same hazard.  Experimental: this forces non-ALU delays in the
instruction scheduler and is expected to cost performance.
"""

import sys
from pathlib import Path

FILES = ('src/freedreno/ir3/ir3_delay.c', 'src/freedreno/ir3/ir3_legalize.c')
OLD = 'compiler->dev_id->chip_id == UINT64_C(0x44051431)'
NEW = ('(compiler->dev_id->chip_id == UINT64_C(0x44051431) || '
       'compiler->dev_id->chip_id == UINT64_C(0x06030500))')


def main():
    changed = 0
    for name in FILES:
        path = Path(name)
        text = path.read_text()
        if NEW in text:
            print(f'{name}: A642L delay quirk already present')
            continue
        if OLD not in text:
            sys.exit(f'{name}: A850 delay quirk anchor missing')
        count = text.count(OLD)
        path.write_text(text.replace(OLD, NEW))
        changed += count
        print(f'{name}: A642L delay quirk ({count} sites)')
    if not changed:
        print('a642l_delay_quirk: already present')


if __name__ == '__main__':
    main()
