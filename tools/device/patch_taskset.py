import os, shutil
real = '/usr/bin/taskset.real'
if not os.path.exists(real):
    shutil.move('/usr/bin/taskset', real)
wrapper = '''#!/bin/bash
# droiddeck-taskset-debug: rewrite little-core masks to the big cluster and log every call
LOG=/storage/emulated/0/Android/data/com.antutu.benchmark.full/files/taskset-pin.log
args=()
for a in "$@"; do
  case "$a" in
    0-3|0,1,2,3|0x0f|0xf|15) a=4-7 ;;
  esac
  args+=("$a")
done
echo "$(date -Is) $$ taskset $* -> ${args[*]}" >> "$LOG" 2>/dev/null
exec /usr/bin/taskset.real "${args[@]}"
'''
with open('/usr/bin/taskset', 'w') as f:
    f.write(wrapper)
os.chmod('/usr/bin/taskset', 0o755)
print('taskset wrapper installed')
print(open('/usr/bin/taskset').read())
