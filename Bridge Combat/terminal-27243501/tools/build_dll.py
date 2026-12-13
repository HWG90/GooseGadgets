"""Build the 8.0.1 Bridge weapon menu DLL from the ported source, run every fixture mode under Wine with no display,
place it in the package (manifest native + weapon_menu_binary.lua). Usage: python3 -I build_dll.py <port-27243501 dir> <scratch>"""
import hashlib, json, os, re, shutil, subprocess, sys, time
from pathlib import Path
ZIG = os.environ.get('ZIG', 'zig')  # Zig 0.14.1
out, scratch = Path(sys.argv[1]), Path(sys.argv[2]); scratch.mkdir(parents=True, exist_ok=True)
d = out / 'dll'
env0 = dict(os.environ, ZIG_GLOBAL_CACHE_DIR=str(scratch / 'zig-g'), ZIG_LOCAL_CACHE_DIR=str(scratch / 'zig-l'))
common = ['nice', '-n', '19', ZIG, 'c++', '-target', 'x86_64-windows-gnu', '-std=c++17', '-fms-extensions', '-fno-rtti', '-O2']
cpp, fixture = d / 'native/weapon_menu.cpp', d / 'tests/native_weapon_menu_tests.cpp'
out_dll, exe = scratch / 'BridgeCombatWeaponMenu.dll', scratch / 'bridge_fixture.exe'
subprocess.run(common + ['-shared', str(cpp), '-o', str(out_dll)], env=env0, check=True)
subprocess.run(common + ['-UNDEBUG', str(fixture), '-o', str(exe)], env=env0, check=True)
modes = sorted(set(re.findall(r'mode=="([a-z0-9-]+)"', fixture.read_text())))
env = {k: v for k, v in env0.items() if k not in ('DISPLAY', 'WAYLAND_DISPLAY')}
env.update(WINEPREFIX=str(scratch / 'wine-prefix'), WINEDEBUG='-all', WINEDLLOVERRIDES='winemenubuilder.exe=d;winedbg.exe=d;mscoree=;mshtml=')
subprocess.run(['wine', 'cmd', '/c', 'exit'], env=env, check=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=180)
results = []
for mode in ['ordinary'] + modes:
    try:
        r = subprocess.run(['nice', '-n', '19', 'wine', str(exe), mode], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=int(os.environ.get('BRIDGE_FIXTURE_TIMEOUT', '25')))
        row = {'mode': mode, 'code': r.returncode, 'output': r.stdout.decode(errors='replace')[-800:]}
    except subprocess.TimeoutExpired:
        row = {'mode': mode, 'code': None, 'output': 'timeout'}
    results.append(row)
    if row['code'] != 0: print('FAIL', mode, row['output'][-400:], flush=True)
subprocess.run(['wineserver', '-k'], env=env, check=False)
passed = sum(1 for r in results if r['code'] == 0)
sha = hashlib.sha256(out_dll.read_bytes()).hexdigest()
final = d / ('BridgeCombatWeaponMenu-%s.dll' % sha[:12])
for stale in d.glob('BridgeCombatWeaponMenu-*.dll'): stale.unlink()
final.write_bytes(out_dll.read_bytes())
(d / 'build-receipt.json').write_text(json.dumps({'file': final.name, 'sha256': sha, 'bytes': final.stat().st_size,
    'source_sha256': hashlib.sha256(cpp.read_bytes()).hexdigest(), 'target': '27243501 (no build identity)',
    'fixture_modes': len(results), 'fixture_passed': passed, 'results': results}, indent=1) + '\n')
print('dll', final.name, 'fixture modes', passed, '/', len(results))
assert passed == len(results)
pkg = out / 'goose_bridge_combat'
for stale in (pkg / 'native').glob('*.dll'): stale.unlink()
name = 'native/' + final.name
(pkg / name).write_bytes(final.read_bytes())
(pkg / 'src/weapon_menu_binary.lua').write_text('-- Generated from the rebuilt original weapon menu (native-work/bridge-original).\n'
    'return {available=true,file=%s,sha256=%s,bytes=%d}\n' % (json.dumps(name), json.dumps(sha), final.stat().st_size))
m = json.loads((pkg / 'manifest.json').read_text()); m['native'] = {'file': name, 'sha256': sha, 'api': 1}
(pkg / 'manifest.json').write_text(json.dumps(m, indent=2) + '\n')
