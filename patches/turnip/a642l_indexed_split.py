#!/usr/bin/env python3
"""Adreno 642L: allow the A830/A831 indexed-draw split workaround on the 642L.

Extends apply_a830_indexed_draw_split.py so the diagnostic knob
TU_DIAGNOSTIC_SPLIT_INDEXED=1 can enable chunked indexed draws (chunk size via
TU_DIAGNOSTIC_INDEXED_CHUNK) on chip 0x06030500, and allows the split helper
on A6XX for that chip.  Experimental; the application default remains off.
"""

import sys
from pathlib import Path

from mesa_edit import replace

DEVICE = 'src/freedreno/vulkan/tu_device.cc'
CMD = 'src/freedreno/vulkan/tu_cmd_buffer.cc'

DEV_OLD = '''      device->split_indexed_draws =
         physical_device->info->chip >= A8XX &&
         debug_get_bool_option("TU_DIAGNOSTIC_SPLIT_INDEXED", split_default);
'''
DEV_NEW = '''      device->split_indexed_draws =
         (physical_device->info->chip >= A8XX ||
          physical_device->dev_id.chip_id == UINT64_C(0x06030500)) &&
         debug_get_bool_option("TU_DIAGNOSTIC_SPLIT_INDEXED", split_default);
'''

CMD_OLD = '''   if (CHIP < A8XX || !cmd->device->split_indexed_draws ||
       instanceCount != 1 || indexCount <= cmd->device->indexed_draw_chunk)
      return false;
'''
CMD_NEW = '''   if ((CHIP < A8XX &&
        cmd->device->physical_device->dev_id.chip_id != UINT64_C(0x06030500)) ||
       !cmd->device->split_indexed_draws ||
       instanceCount != 1 || indexCount <= cmd->device->indexed_draw_chunk)
      return false;
'''


def main():
    replace(DEVICE, DEV_OLD, DEV_NEW, 'A642L indexed draw split enable')
    replace(CMD, CMD_OLD, CMD_NEW, 'A642L indexed draw split helper gate')
    print('a642l_indexed_split: done')


if __name__ == '__main__':
    main()
