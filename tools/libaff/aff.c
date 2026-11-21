#define _GNU_SOURCE
#include <sched.h>
#include <stdio.h>
#include <unistd.h>
#include <string.h>
#include <stdarg.h>
#include <dlfcn.h>

#define LOG "/storage/emulated/0/Android/data/com.antutu.benchmark.full/files/aff.log"

static int (*real_setaff)(pid_t, size_t, const cpu_set_t *);
static int (*real_getaff)(pid_t, size_t, cpu_set_t *);

static void logmsg(const char *fmt, ...) {
  FILE *f = fopen(LOG, "a");
  if (!f) return;
  va_list ap; va_start(ap, fmt);
  vfprintf(f, fmt, ap);
  va_end(ap);
  fclose(f);
}

static void to_big(cpu_set_t *set) {
  CPU_ZERO(set);
  for (int i = 4; i < 8; i++) CPU_SET(i, set);
}

static int only_little(const cpu_set_t *set, size_t size) {
  for (size_t i = 0; i < size * 8 && i < CPU_SETSIZE; i++) {
    if (CPU_ISSET(i, set) && i > 3) return 0;
  }
  return 1;
}

__attribute__((constructor)) static void init(void) {
  real_setaff = dlsym(RTLD_NEXT, "sched_setaffinity");
  real_getaff = dlsym(RTLD_NEXT, "sched_getaffinity");
  cpu_set_t set;
  to_big(&set);
  if (real_setaff) real_setaff(0, sizeof(set), &set);
  logmsg("init pid=%d tid=%ld forced 4-7\n", getpid(), (long)gettid());
}

int sched_setaffinity(pid_t pid, size_t size, const cpu_set_t *mask) {
  if (!real_setaff) real_setaff = dlsym(RTLD_NEXT, "sched_setaffinity");
  char buf[256]; int n = 0;
  for (size_t i = 0; i < size * 8 && i < CPU_SETSIZE && n < 200; i++) {
    if (CPU_ISSET(i, mask)) n += snprintf(buf + n, sizeof(buf) - n, "%zu,", i);
  }
  logmsg("setaffinity pid=%d tid=%ld size=%zu mask=%s\n", pid, (long)gettid(), size, buf);
  if (only_little(mask, size)) {
    cpu_set_t newmask;
    to_big(&newmask);
    logmsg("rewrite pid=%d -> 4-7\n", pid);
    return real_setaff(pid, sizeof(newmask), &newmask);
  }
  return real_setaff(pid, size, mask);
}

int sched_getaffinity(pid_t pid, size_t size, cpu_set_t *mask) {
  if (!real_getaff) real_getaff = dlsym(RTLD_NEXT, "sched_getaffinity");
  return real_getaff(pid, size, mask);
}
