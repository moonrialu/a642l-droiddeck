import json, pathlib, subprocess, sys
root = pathlib.Path(sys.argv[1]); name = sys.argv[2]; out = sys.argv[3]
ec = list(root.glob('build-ec/**/libarm64ecfex*.dll'))
wow = list(root.glob('build-wow/**/libwow64fex*.dll'))
unix = {n: list(root.glob(f'build-unix/**/{n}')) for n in ('libarm64ecfex.so','libwow64fex.so')}
if not ec or not wow or not all(unix.values()): sys.exit(f'missing dlls {ec} {wow} {unix}')
pkg = pathlib.Path('/tmp/pkg-'+name); subprocess.run(['rm','-rf',str(pkg)])
win = pkg/'files/lib/wine/aarch64-windows'; un = pkg/'files/lib/wine/aarch64-unix'
win.mkdir(parents=True); un.mkdir(parents=True)
(win/'libarm64ecfex.dll').write_bytes(ec[0].read_bytes()); (win/'libwow64fex.dll').write_bytes(wow[0].read_bytes())
for n,src in unix.items(): (un/n).write_bytes(src[0].read_bytes())
profile={'type':'FEXCore-Linux','versionName':name,'versionCode':5,'description':name,'author':'local',
 'files':[{'source':f'files/lib/wine/aarch64-windows/{n}','target':f'${{proton}}/files/lib/wine/aarch64-windows/{n}'} for n in ('libarm64ecfex.dll','libwow64fex.dll')] +
         [{'source':f'files/lib/wine/aarch64-unix/{n}','target':f'${{proton}}/files/lib/wine/aarch64-unix/{n}'} for n in ('libarm64ecfex.so','libwow64fex.so')]}
(pkg/'profile.json').write_text(json.dumps(profile, indent=2))
subprocess.run(f"cd {pkg} && tar -cf - . | zstd -19 -q -f -o {out}", shell=True, check=True)
print(out, pathlib.Path(out).stat().st_size)
