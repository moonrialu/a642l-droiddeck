#!/usr/bin/env python3
"""Adreno 642L: speed up emulated 8-bit SSBO storage.

Adjacent byte SSBO accesses at a 4-byte aligned base are vectorized in NIR and
lowered to a single 16/32-bit load/store plus unpack/pack.  The widened access
is guarded by get_ssbo_size (rounded down to 16-bit units, conservative) and
falls back to byte accesses for partial ranges, preserving per-byte
robustBufferAccess behaviour.  Unaligned bases keep the scalar ldib/stib path.
"""

import sys
from pathlib import Path

from mesa_edit import replace

IR3_NIR = 'src/freedreno/ir3/ir3_nir.c'
TU_SHADER = 'src/freedreno/vulkan/tu_shader.cc'

VECTORIZE_OLD = '   if ((low->intrinsic == nir_intrinsic_load_ssbo && low->def.bit_size == 8) ||\n       (low->intrinsic == nir_intrinsic_store_ssbo &&\n        low->src[0].ssa->bit_size == 8)) {\n      return false;\n   }\n'

VECTORIZE_NEW = '   if ((low->intrinsic == nir_intrinsic_load_ssbo && low->def.bit_size == 8) ||\n       (low->intrinsic == nir_intrinsic_store_ssbo &&\n        low->src[0].ssa->bit_size == 8)) {\n      /* 642L: allow adjacent byte SSBO accesses to vectorize when the base is\n       * 4-byte aligned; tu_shader lowers the resulting u8 vectors to 16/32-bit\n       * loads/stores with unpack/pack.\n       */\n      return num_components >= 2 && num_components <= 4 &&\n             align_mul >= 4 && align_offset % 4 == 0;\n   }\n'

DESCRIPTOR_ANCHOR = 'static bool\ntu_nir_lower_ssbo_descriptor(nir_shader *shader,\n                             struct tu_device *dev)\n'

FN = 'static bool\nlower_ssbo_8bit_vector_instr(nir_builder *b, nir_intrinsic_instr *intr, void *data)\n{\n   bool is_load = intr->intrinsic == nir_intrinsic_load_ssbo;\n   bool is_store = intr->intrinsic == nir_intrinsic_store_ssbo;\n   if (!is_load && !is_store)\n      return false;\n\n   nir_def *val = is_store ? intr->src[0].ssa : &intr->def;\n   if (val->bit_size != 8 || val->num_components < 2 || val->num_components > 4)\n      return false;\n\n   unsigned ncomp = val->num_components;\n   nir_def *buf = is_store ? intr->src[1].ssa : intr->src[0].ssa;\n   nir_def *off = is_store ? intr->src[2].ssa : intr->src[1].ssa;\n   enum gl_access_qualifier access = nir_intrinsic_access(intr);\n   unsigned align_mul = nir_intrinsic_align_mul(intr);\n   unsigned align_offset = nir_intrinsic_align_offset(intr);\n   unsigned shift = nir_intrinsic_offset_shift(intr);\n   /* The merged 8-bit vector keeps the offset/shift encoding of the original\n    * byte accesses (offset in units of 1 << shift bytes).  Scalar fallbacks\n    * below take plain byte offsets.\n    */\n   b->cursor = nir_before_instr(&intr->instr);\n   nir_def *byte_off = shift ? nir_ishl_imm(b, off, shift) : off;\n\n   if (ncomp == 3 || nir_intrinsic_align(intr) < ncomp) {\n      if (is_load) {\n         nir_def *comps[4];\n         for (unsigned j = 0; j < ncomp; j++) {\n            nir_def *o = j ? nir_iadd_imm(b, byte_off, j) : byte_off;\n            comps[j] = nir_load_ssbo(b, 1, 8, buf, o,\n                  .access = access, .align_mul = 1, .align_offset = 0,\n                  .offset_shift = 0);\n         }\n         nir_def_rewrite_uses(&intr->def, nir_vec(b, comps, ncomp));\n      } else {\n         for (unsigned j = 0; j < ncomp; j++) {\n            nir_def *o = j ? nir_iadd_imm(b, byte_off, j) : byte_off;\n            nir_store_ssbo(b, nir_channel(b, val, j), buf, o,\n                  .write_mask = 1, .access = access, .align_mul = 1,\n                  .align_offset = 0, .offset_shift = 0);\n         }\n      }\n      nir_instr_remove(&intr->instr);\n      return true;\n   }\n\n   /* Only widen when the whole 16/32-bit access is inside the buffer range;\n    * otherwise fall back to byte accesses, which the hardware bounds-checks\n    * per byte.  nir_get_ssbo_size returns the range rounded down to 16-bit\n    * units, so it is conservative here.\n    */\n   nir_def *need = nir_imm_int(b, ncomp);\n   nir_def *size = nir_get_ssbo_size(b, 32, buf, .access = access);\n   nir_def *ok = nir_iand(b, nir_uge(b, size, need),\n                          nir_ult(b, byte_off,\n                                  nir_iadd_imm(b, nir_isub(b, size, need), 1)));\n   unsigned bits = ncomp * 8;\n\n   if (is_load) {\n      nir_def *wide = NULL, *scalar = NULL;\n      nir_if *nif = nir_push_if(b, ok);\n      {\n         nir_def *w = nir_load_ssbo(b, 1, bits, buf, off,\n               .access = access, .align_mul = align_mul,\n               .align_offset = align_offset, .offset_shift = shift);\n         wide = nir_unpack_bits(b, w, 8);\n      }\n      nir_push_else(b, nif);\n      {\n         nir_def *comps[4];\n         for (unsigned j = 0; j < ncomp; j++) {\n            nir_def *o = j ? nir_iadd_imm(b, byte_off, j) : byte_off;\n            comps[j] = nir_load_ssbo(b, 1, 8, buf, o,\n                  .access = access, .align_mul = 1, .align_offset = 0,\n                  .offset_shift = 0);\n         }\n         scalar = nir_vec(b, comps, ncomp);\n      }\n      nir_pop_if(b, nif);\n      nir_def *ph = nir_if_phi(b, wide, scalar);\n      nir_def_rewrite_uses(&intr->def, ph);\n   } else {\n      nir_if *nif = nir_push_if(b, ok);\n      {\n         nir_def *packed = nir_pack_bits(b, val, bits);\n         nir_store_ssbo(b, packed, buf, off,\n               .write_mask = 1, .access = access, .align_mul = align_mul,\n               .align_offset = align_offset, .offset_shift = shift);\n      }\n      nir_push_else(b, nif);\n      {\n         for (unsigned j = 0; j < ncomp; j++) {\n            nir_def *o = j ? nir_iadd_imm(b, byte_off, j) : byte_off;\n            nir_store_ssbo(b, nir_channel(b, val, j), buf, o,\n                  .write_mask = 1, .access = access, .align_mul = 1,\n                  .align_offset = 0, .offset_shift = 0);\n         }\n      }\n      nir_pop_if(b, nif);\n   }\n   nir_instr_remove(&intr->instr);\n   return true;\n}'

WRAPPER = 'static bool\ntu_nir_lower_ssbo_8bit_vector(nir_shader *shader, struct tu_device *dev)\n{\n   if (!dev->physical_device->info->props.storage_8bit)\n      return false;\n   return nir_shader_intrinsics_pass(shader, lower_ssbo_8bit_vector_instr,\n                                     nir_metadata_control_flow, dev);\n}\n\n'

CALL_OLD = '   /* This has to happen after finalizing, so that we know the final bitsize\n    * after vectorizing.\n    */\n   NIR_PASS(_, nir, tu_nir_lower_ssbo_descriptor, dev);\n'

CALL_NEW = '   /* Lower vectorized 8-bit SSBO accesses to 16/32-bit loads/stores. This has\n    * to happen before the 8-bit descriptor index adjustment below.\n    */\n   NIR_PASS(_, nir, tu_nir_lower_ssbo_8bit_vector, dev);\n\n   /* This has to happen after finalizing, so that we know the final bitsize\n    * after vectorizing.\n    */\n   NIR_PASS(_, nir, tu_nir_lower_ssbo_descriptor, dev);\n'

def main():
    replace(IR3_NIR, VECTORIZE_OLD, VECTORIZE_NEW, '8-bit SSBO vectorization gate')
    replace(TU_SHADER, DESCRIPTOR_ANCHOR, FN + '\n' + WRAPPER + DESCRIPTOR_ANCHOR,
            '8-bit SSBO vector lowering pass')
    replace(TU_SHADER, CALL_OLD, CALL_NEW, 'call 8-bit SSBO vector lowering')
    print('a642l_8bit_vectorize: done')


if __name__ == '__main__':
    main()
