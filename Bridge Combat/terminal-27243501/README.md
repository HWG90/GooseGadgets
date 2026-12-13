# Bridge Combat 0.1.17 on Steam build 27243501 (Update 8.0.1)

The 0.1.17 Experimental Armory terminal for Helldivers 2 Update 8.0.1 (Steam build 27243501), for Live Lua Loader (LuaJIT build) on Linux/Proton. It follows [terminal-26251122](../terminal-26251122/README.md): same design and same features, plus the 8.0.0 and 8.0.1 ports and the fixes below.

Package: `goose_bridge_combat/`, version `0.1.17-experimental-27243501.7`, LLL only. Source: HWG90/linux-hd2 `indev/bridge-combat-27243501` at 02366006. `goose_bridge_combat-RECEIPT.json` lists every file's hash.

## What changed since 26251122.12

- **No build lock.** The package no longer refuses a game build by its PE stamp. Every address is proven by its bytes when the package starts, and the stamps show up only in the log. After a small game update it carries on. After a bigger one, the feature whose code it can't prove stays off and the log names it.
- **No code warm-up.** On 26251122 the mod called one `ret` per encrypted page to make the game decrypt it. From 27243501.1 it never runs game code to warm a page. It reads each page it needs, one per frame, and waits until the game itself has run it. The weapon menu waits for its pages without blocking the bridge animation (`.3`).
- **First weapon key on a fresh ship (`.5`).** If the diver is still unarmed when combat turns on, slot 1 is drawn, so the first weapon key isn't lost before the game's own draw. A slot you picked is kept. Test `tools/first_draw_fixture.lua`.
- **Support weapons from the terminal on a fresh ship (`.6`, `.7`).** A support weapon picked at the terminal arrives in your hands again. The weapon menu no longer holds back the delivery while its game code is still cold, and the drop step binds only when it is first used.
- **Clearer waits (`.2`, `.4`).** The log names the key or lease state that holds the animation start, and a refusal names its address.
- Ported through 26568081 and 26926980 (8.0.0) on the way. Neither got a standalone release.

## How the port was made

| Step | Tool | Evidence |
| --- | --- | --- |
| Lua and native addresses | `tools/shift_port.py` (needs the update toolkit's `migrate_rvas`, `prooflib` and `relocate` through `HD2_UPDATE_SCRIPTS`, and decrypted captures of both builds) | `evidence/port-map.json`, `evidence/shift-port-apply-receipt.json`, `evidence/apply-lua.json`, `evidence/apply-dll.json` |
| Witnesses | the build workspace's witness checker | `evidence/verify-lua.json`, `evidence/verify-dll.json` |
| Native weapon menu | `tools/build_dll.py` (Zig 0.14.1, x86_64-windows-gnu) | `native/` source; 110 of 110 fixture modes under Wine (`evidence/weapon-menu-build-receipt.json`) |
| Lua fixtures | `tools/run_lua_fixtures.py ../terminal-0.1.14 goose_bridge_combat` (system LuaJIT, nothing else) | 36 of 36 (`evidence/lua-fixture-results.json`) |

## Install

Copy the whole `goose_bridge_combat` folder into LLL's `Helldivers2/Mods`. Under Proton that is `compatdata/553850/pfx/drive_c/users/steamuser/AppData/Local/LLL/Helldivers2/Mods`. Turn off any other Bridge Combat copy, including the one in Super LiberTEA LE. Combat starts Off, and the terminal is enabled.

## Validation

Offline: the fixtures above. In game, on Linux under Proton with LLL R38 for 27243501: the full harness run (ship, bridge, combat on with "Bridge animation active", weapon menu, briefing, mission and back) passed in final pass 7 and again in final pass 8, 94 of 94 checks, with no crash.

## Not done

- No BSL variant.
- The 0.1.17 limits remain: no fitted cabinet collision, and no weapon holstering during emotes.
- Combat has to be switched on again after each mission.
