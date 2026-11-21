import pathlib, shutil, datetime
p = pathlib.Path('/usr/local/bin/droiddeck-session')
LOG = '/storage/emulated/0/Download/droiddeck-pin.log'
t = p.read_text()
if '# droiddeck-pin-debug' not in t:
    shutil.copy2(p, str(p) + '.bak-pin')
    lines = t.split('\n')
    inject = [
        '# droiddeck-pin-debug: pin the game client to the big cluster (A78, CPUs 4-7)',
        'export BL_CLIENT_CPUS=4-7',
        'export BL_GAME_CPUS=4-7',
        'echo "== droiddeck-pin: client=$BL_CLIENT_CPUS game=$BL_GAME_CPUS started=$(date -Is) allowed=$(grep Cpus_allowed_list /proc/self/status)" >> ' + LOG,
    ]
    lines[1:1] = inject
    p.write_text('\n'.join(lines))
    print('patched droiddeck-session')
else:
    print('already patched')
with open(LOG, 'a') as f:
    f.write('== droiddeck-pin: patch script ran %s\n' % datetime.datetime.now().isoformat())
print('\n'.join(p.read_text().split('\n')[:8]))
