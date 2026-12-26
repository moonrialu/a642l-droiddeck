#!/usr/bin/env python3
"""Adreno 642L: speed up emulated 8-bit SSBO storage.

Turnip emulates 8-bit SSBO storage with one scalar ldib/stib per byte through
the R8_UINT descriptor.  Adjacent byte accesses at a 4-byte aligned offset can
instead be served by a single 16/32-bit load/store from the normal buffer
descriptor: enable NIR vectorization of 8-bit SSBO accesses when the base is
4-byte aligned, then lower the resulting u8 vectors to 16/32-bit accesses with
unpack/pack (and 16+8 split for 3-byte groups so nothing over-fetches).

This keeps scalar 8-bit accesses for unaligned bases; correctness is unchanged.
"""

import sys
from pathlib import Path

from mesa_edit import replace

IR3_NIR = 'src/freedreno/ir3/ir3_nir.c'
TU_SHADER = 'src/freedreno/vulkan/tu_shader.cc'

VECTORIZE_OLD = '''   if ((low->intrinsic == nir_intrinsic_load_ssbo && low->def.bit_size == 8) ||
       (low->intrinsic == nir_intrinsic_store_ssbo &&
        low->src[0].ssa->bit_size == 8)) {
      return false;
   }
'''

VECTORIZE_NEW = '''   if ((low->intrinsic == nir_intrinsic_load_ssbo && low->def.bit_size == 8) ||
       (low->intrinsic == nir_intrinsic_store_ssbo &&
        low->src[0].ssa->bit_size == 8)) {
      /* 642L: allow adjacent byte SSBO accesses to vectorize when the base is
       * 4-byte aligned; tu_shader lowers the resulting u8 vectors to 16/32-bit
       * loads/stores with unpack/pack.
       */
      return num_components >= 2 && num_components <= 4 &&
             align_mul >= 4 && align_offset % 4 == 0;
   }
'''

DESCRIPTOR_ANCHOR = '''static bool
tu_nir_lower_ssbo_descriptor(nir_shader *shader,
                             struct tu_device *dev)
'''

LOWER_PASS = '''static bool
lower_ssbo_8bit_vector_instr(nir_builder *b, nir_intrinsic_instr *intr, void *data)
{
   bool is_load = intr->intrinsic == nir_intrinsic_load_ssbo;
   bool is_store = intr->intrinsic == nir_intrinsic_store_ssbo;
   if (!is_load && !is_store)
      return false;

   nir_def *val = is_store ? intr->src[0].ssa : &intr->def;
   if (val->bit_size != 8 || val->num_components < 2)
      return false;

   unsigned ncomp = val->num_components;
   if (ncomp > 4)
      return false;
   unsigned wide_bytes = ncomp == 3 ? 2 : ncomp;
   if (nir_intrinsic_align(intr) < wide_bytes)
      return false;

   b->cursor = nir_before_instr(&intr->instr);

   if (is_load) {
      nir_def *buf = intr->src[0].ssa;
      nir_def *off = intr->src[1].ssa;
      nir_def *res = NULL;
      if (ncomp == 3) {
         nir_def *w = nir_load_ssbo(b, 1, 16, buf, off,
               .access = nir_intrinsic_access(intr),
               .align_mul = nir_intrinsic_align_mul(intr),
               .align_offset = nir_intrinsic_align_offset(intr),
               .offset_shift = nir_intrinsic_offset_shift(intr));
         nir_def *two = nir_unpack_bits(b, w, 8);
         nir_def *b2 = nir_load_ssbo(b, 1, 8, buf, nir_iadd_imm(b, off, 2),
               .access = nir_intrinsic_access(intr),
               .align_mul = 1,
               .align_offset = 0,
               .offset_shift = 0);
         res = nir_vec3(b, nir_channel(b, two, 0), nir_channel(b, two, 1), b2);
      } else {
         unsigned bits = ncomp * 8;
         nir_def *w = nir_load_ssbo(b, 1, bits, buf, off,
               .access = nir_intrinsic_access(intr),
               .align_mul = nir_intrinsic_align_mul(intr),
               .align_offset = nir_intrinsic_align_offset(intr),
               .offset_shift = nir_intrinsic_offset_shift(intr));
         res = nir_unpack_bits(b, w, 8);
      }
      nir_def_rewrite_uses(&intr->def, res);
      nir_instr_remove(&intr->instr);
      return true;
   }

   nir_def *buf = intr->src[1].ssa;
   nir_def *off = intr->src[2].ssa;
   if (ncomp == 3) {
      nir_def *lo = nir_pack_bits(b, nir_channels(b, val, nir_component_mask(2)), 16);
      nir_store_ssbo(b, lo, buf, off,
            .write_mask = 1,
            .access = nir_intrinsic_access(intr),
            .align_mul = nir_intrinsic_align_mul(intr),
            .align_offset = nir_intrinsic_align_offset(intr),
            .offset_shift = nir_intrinsic_offset_shift(intr));
      nir_store_ssbo(b, nir_channel(b, val, 2), buf, nir_iadd_imm(b, off, 2),
            .write_mask = 1,
            .access = nir_intrinsic_access(intr),
            .align_mul = 1,
            .align_offset = 0,
            .offset_shift = nir_intrinsic_offset_shift(intr));
      nir_instr_remove(&intr->instr);
      return true;
   }

   unsigned bits = ncomp * 8;
   nir_def *packed = nir_pack_bits(b, val, bits);
   nir_store_ssbo(b, packed, buf, off,
         .write_mask = 1,
         .access = nir_intrinsic_access(intr),
         .align_mul = nir_intrinsic_align_mul(intr),
         .align_offset = nir_intrinsic_align_offset(intr),
         .offset_shift = nir_intrinsic_offset_shift(intr));
   nir_instr_remove(&intr->instr);
   return true;
}

static bool
tu_nir_lower_ssbo_8bit_vector(nir_shader *shader, struct tu_device *dev)
{
   if (!dev->physical_device->info->props.storage_8bit)
      return false;
   return nir_shader_intrinsics_pass(shader, lower_ssbo_8bit_vector_instr,
                                     nir_metadata_control_flow, dev);
}

static bool
tu_nir_lower_ssbo_descriptor(nir_shader *shader,
                             struct tu_device *dev)
'''

CALL_OLD = '''   /* This has to happen after finalizing, so that we know the final bitsize
    * after vectorizing.
    */
   NIR_PASS(_, nir, tu_nir_lower_ssbo_descriptor, dev);
'''

CALL_NEW = '''   /* Lower vectorized 8-bit SSBO accesses to 16/32-bit loads/stores. This has
    * to happen before the 8-bit descriptor index adjustment below.
    */
   NIR_PASS(_, nir, tu_nir_lower_ssbo_8bit_vector, dev);

   /* This has to happen after finalizing, so that we know the final bitsize
    * after vectorizing.
    */
   NIR_PASS(_, nir, tu_nir_lower_ssbo_descriptor, dev);
'''


def main():
    replace(IR3_NIR, VECTORIZE_OLD, VECTORIZE_NEW, '8-bit SSBO vectorization gate')
    replace(TU_SHADER, DESCRIPTOR_ANCHOR, LOWER_PASS,
            '8-bit SSBO vector lowering pass')
    replace(TU_SHADER, CALL_OLD, CALL_NEW, 'call 8-bit SSBO vector lowering')
    print('a642l_8bit_vectorize: done')


if __name__ == '__main__':
    main()
