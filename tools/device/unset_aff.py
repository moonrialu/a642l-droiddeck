import json, pathlib
p = pathlib.Path('/root/.config/droiddeck/game-environment.json')
d = json.loads(p.read_text())
d.get('shared', {}).pop('FEX_AFFINITY', None)
p.write_text(json.dumps(d))
print('FEX_AFFINITY removed')
