# What the Adreno 642L cannot do in hardware

The 642L is `a6xx_gen4`, chip `0x06030500`: 2 CCUs, 512 ALUs, shared GMEM.
Compared with what Turnip exposes on a7xx/a8xx:

## Absent from the silicon

| Feature | Situation |
|---|---|
| Ray tracing (`VK_KHR_ray_query`, `ray_tracing_pipeline`) | no a6xx has it (starts at A740) |
| Variable rate shading (`VK_KHR_fragment_shading_rate`) | a7xx gen2+ |
| `VK_EXT_image_processing` | a7xx gen2+ |
| UBWC on UAV/SSBO (`supports_uav_ubwc`) | a7xx gen1+; a6xx only images/color/depth use UBWC |
| 64-bit atomics on SSBO/images | a7xx |
| Wide lines (`lineWidth > 1`) | `line_width_max = 1.0` on a6xx |
| 8 descriptor sets | `max_sets = 5` on a6xx |
| Vulkan 1.4 conformance | a6xx is 1.3-conformant; 1.4 starts at a7xx |
| Native mesh shaders | no Adreno has them; DD-Turnip's Linux runtime emulates via compute |
| Vulkan video decode/encode | not implemented in Turnip |
| Native 8-bit storage | not in a6xx; Turnip emulates with an `R8_UINT` descriptor + `isam.v` |
| Coherent UBWC flag / UBWC caches | a7xx |

## Present in hardware and used by Turnip

LSE atomics, DotProd, FP16/ASIMD16, CRC, AES/SHA/PMULL, LRCPC, **16-bit
storage**, multiview/multiview-mask, tessellation and geometry shaders, **LRZ**
(with fast-clear and feedback), GMEM tiling, ASTC HDR, sampler min/max, four
transform-feedback streams, **LPAC**, `dp2acc`/`dp4acc`.

## Forced/emulated in our build

1. **`VK_KHR_8bit_storage`** — enabled by default (`storage_8bit=True`). It is
   descriptor-based emulation, not the native a7xx path, hence the
   `FD_DEV_FEATURES=storage_8bit=0` escape hatch and the outstanding need to
   validate it with a real workload.
2. **`has_early_preamble`** — the gen3/4 mechanism exists but Turnip leaves it
   off because of the `rcp` hazard seen on a660. Testable, but a correctness
   risk.

## Platform limits that also matter

- **Clock**: the max OPP depends on speed bin and thermals — observed 450-550
  MHz on this unit; 608 MHz exists only on some SM7325 bins. `PWR_MAX` removes
  the governor's reluctance, not the OPP ceiling.
- **Memory**: unified — "VRAM" comes out of the same 7.4 GiB, so the real limit
  is RAM/swap, not GPU memory.
- **CPU**: A78/A55 have no SVE, no I8MM/BF16/AFP; the FEX JIT emits 128-bit
  NEON and uses LSE/DotProd/FP16/CRC only.

## Practical summary

- **Impossible**: ray tracing, VRS, image processing, native mesh shaders, UBWC
  on UAV, 64-bit atomics, wide lines, conformant Vulkan 1.4.
- **Possible**: LRZ, GMEM, 16-bit storage, LSE/DotProd/FP16, emulated 8-bit
  storage (already on) and emulated mesh shaders (Linux runtime only).
- The remaining Hollow Knight bottleneck was **not GPU hardware**: it was the
  game pinned to the A55 cores, plus shared RAM.
