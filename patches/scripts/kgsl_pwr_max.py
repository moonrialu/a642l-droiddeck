#!/usr/bin/env python3
"""KGSL power constraint (PWR_MAX) for the Adreno 642L.

The stock KGSL governor ramps the GPU based on load, and nothing in Turnip
tells it that a Vulkan queue wants the top power level.  Qualcomm's UMDs set
the per-context power constraint, which keeps the GPU at its highest
available frequency while that context is active.

This kernel (msm-5.4 on the Nothing Phone (1)) has no
IOCTL_KGSL_DEVICE_CONSTRAINT; the constraint is set through
IOCTL_KGSL_SETPROPERTY with KGSL_PROP_PWR_CONSTRAINT and a
struct kgsl_device_constraint carrying KGSL_CONSTRAINT_PWRLEVEL /
KGSL_CONSTRAINT_PWR_MAX (see adreno_setproperty() in the kernel).

This patch:
  * sets KGSL_CONTEXT_PWR_CONSTRAINT on the draw context (retrying without
    the flag if the kernel refuses it),
  * requests PWR_MAX at queue creation and re-arms it every 1000 submissions
    (the kernel drops the constraint when the context goes idle),
  * keeps an escape hatch: TU_KGSL_PWR_MAX=0 disables it.
"""

import sys
from pathlib import Path

from mesa_edit import replace

KGSL_CC = 'src/freedreno/vulkan/tu_knl_kgsl.cc'
QUEUE_H = 'src/freedreno/vulkan/tu_queue.h'

QUEUE_ANCHOR = '''   int fence;           /* timestamp/fence of the last queue submission */
'''

QUEUE_FIELD = '''   int fence;           /* timestamp/fence of the last queue submission */
   unsigned pwr_max_submits; /* submissions since the last PWR_MAX re-arm */
'''

FLAGS_ANCHOR = '''      .flags = KGSL_CONTEXT_SAVE_GMEM |
              KGSL_CONTEXT_NO_GMEM_ALLOC |
              KGSL_CONTEXT_PREAMBLE,
'''

FLAGS_NEW = '''      .flags = KGSL_CONTEXT_SAVE_GMEM |
              KGSL_CONTEXT_NO_GMEM_ALLOC |
              KGSL_CONTEXT_PREAMBLE |
              KGSL_CONTEXT_PWR_CONSTRAINT,
'''

CTX_ANCHOR = '''   int ret = safe_ioctl(dev->physical_device->local_fd, IOCTL_KGSL_DRAWCTXT_CREATE, &req);
   if (ret)
      return ret;
'''

CTX_NEW = '''   int ret = safe_ioctl(dev->physical_device->local_fd, IOCTL_KGSL_DRAWCTXT_CREATE, &req);
   if (ret) {
      /* Some kernels refuse the PWR_CONSTRAINT context flag; a queue without
       * it still works, it just loses the frequency hint.
       */
      req.flags &= ~KGSL_CONTEXT_PWR_CONSTRAINT;
      ret = safe_ioctl(dev->physical_device->local_fd, IOCTL_KGSL_DRAWCTXT_CREATE, &req);
      if (ret)
         return ret;
   }
'''

HELPER_ANCHOR = '''static int
kgsl_submitqueue_new(struct tu_device *dev, struct tu_queue *queue)
'''

HELPER = '''static void
kgsl_request_pwr_max(struct tu_device *dev, struct tu_queue *queue)
{
   static int enabled = -1;
   static bool logged;

   if (enabled < 0)
      enabled = debug_get_bool_option("TU_KGSL_PWR_MAX", true) ? 1 : 0;
   if (!enabled)
      return;

   struct kgsl_device_constraint_pwrlevel pwrlevel = {
      .level = KGSL_CONSTRAINT_PWR_MAX,
   };
   struct kgsl_device_constraint constraint = {
      .type = KGSL_CONSTRAINT_PWRLEVEL,
      .context_id = queue->msm_queue_id,
      .data = &pwrlevel,
      .size = sizeof(pwrlevel),
   };
   struct kgsl_device_getproperty setprop = {
      .type = KGSL_PROP_PWR_CONSTRAINT,
      .value = &constraint,
      .sizebytes = sizeof(constraint),
   };

   if (safe_ioctl(dev->physical_device->local_fd, IOCTL_KGSL_SETPROPERTY,
                  &setprop) != 0) {
      if (!logged)
         mesa_logw("KGSL PWR_MAX constraint failed: %s", strerror(errno));
   } else if (!logged) {
      mesa_logi("KGSL PWR_MAX constraint armed on context %u",
                queue->msm_queue_id);
   }
   logged = true;
}

static int
kgsl_submitqueue_new(struct tu_device *dev, struct tu_queue *queue)
'''

SUBMIT_ANCHOR = '''   struct tu_kgsl_queue_submit *submit =
      static_cast<struct tu_kgsl_queue_submit *>(_submit);

#if HAVE_PERFETTO
   uint64_t start_ts = tu_perfetto_begin_submit();
#endif
'''

SUBMIT_NEW = '''   struct tu_kgsl_queue_submit *submit =
      static_cast<struct tu_kgsl_queue_submit *>(_submit);

   /* Keep the PWR_MAX constraint alive: KGSL drops it when the context goes
    * idle, so re-arm it periodically instead of on every submission.
    */
   if ((queue->pwr_max_submits++ & 1023) == 0)
      kgsl_request_pwr_max(queue->device, queue);

#if HAVE_PERFETTO
   uint64_t start_ts = tu_perfetto_begin_submit();
#endif
'''


def main():
    replace(QUEUE_H, QUEUE_ANCHOR, QUEUE_FIELD, 'PWR_MAX submit counter')
    replace(KGSL_CC, FLAGS_ANCHOR, FLAGS_NEW, 'KGSL_CONTEXT_PWR_CONSTRAINT')
    replace(KGSL_CC, CTX_ANCHOR, CTX_NEW, 'PWR_CONSTRAINT create fallback')
    replace(KGSL_CC, HELPER_ANCHOR, HELPER, 'kgsl_request_pwr_max helper')
    replace(KGSL_CC, SUBMIT_ANCHOR, SUBMIT_NEW, 'PWR_MAX re-arm on submit')

    text = Path(KGSL_CC).read_text()
    arm = '''   queue->msm_queue_id = req.drawctxt_id;

   kgsl_request_pwr_max(dev, queue);

   return 0;
'''
    old = '''   queue->msm_queue_id = req.drawctxt_id;

   return 0;
'''
    if arm in text:
        print(f'{KGSL_CC}: PWR_MAX at queue creation already present')
    else:
        if old not in text:
            sys.exit(f'{KGSL_CC}: submitqueue_new tail anchor missing')
        Path(KGSL_CC).write_text(text.replace(old, arm, 1))
        print(f'{KGSL_CC}: PWR_MAX at queue creation')


if __name__ == '__main__':
    main()
