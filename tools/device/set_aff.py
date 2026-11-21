import json, pathlib
p = pathlib.Path('/root/.config/droiddeck/game-environment.json')
d = json.loads(p.read_text())
d.setdefault('shared', {})['FEX_AFFINITY'] = '0xF0'
p.write_text(json.dumps(d))
print('FEX_AFFINITY =', d['shared']['FEX_AFFINITY'])
