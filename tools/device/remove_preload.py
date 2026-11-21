import json, pathlib
p = pathlib.Path('/root/.config/droiddeck/game-environment.json')
d = json.loads(p.read_text())
sh = d.get('shared', {})
for k in ('LD_PRELOAD','BL_PIN_CORES','BL_CLIENT_CPUS','BL_GAME_CPUS'):
    sh.pop(k, None)
p.write_text(json.dumps(d))
print('LD_PRELOAD/BL_* removed')
