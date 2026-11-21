import json, pathlib
p = pathlib.Path('/root/.config/droiddeck/game-environment.json')
d = json.loads(p.read_text())
d.setdefault('shared', {}).update({'BL_PIN_CORES': '0', 'BL_CLIENT_CPUS': '4-7', 'BL_GAME_CPUS': '4-7'})
p.write_text(json.dumps(d))
print('BL_PIN_CORES=0 BL_CLIENT_CPUS=4-7 BL_GAME_CPUS=4-7')
