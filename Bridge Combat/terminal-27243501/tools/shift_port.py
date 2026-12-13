"""Goose Bridge Combat 26926980 -> 27243501 (same method as maps/gadget-kit/shift_port.py)

Goose Gadget Kit 26926980 -> 27243501 (Update 8.0.1) with the update skill's relocate.py, the way the in-game
ByteProof locator finds things: in place, a proven neighbour's delta, the only exact then masked match within 0x1000.

  witnesses  every byte string in the tree (hex or Lua decimal escapes) that matches the 26926980 image at a numeric
             literal near it. Relocated in the 8.0.1 capture; the new bytes are read from the capture. A witness on a
             page the capture never held moves by its shift run (maps/diff/game-text-shift-runs.txt) with its call/
             RIP displacements re-aimed, and is then read in game (live/predicted_bytes_readonly.lua; a log of that
             probe in live/predicted-bytes-*.live.log replaces the prediction once the place is confirmed).
  values     game.dll literals the kit uses as addresses: the witness RVAs, the 26926980 port's addresses.json (new
             column), and every other literal of the old map. Code by its first 24 bytes (or its witness), else its
             shift run; .rdata/.data by the instructions that address it (Relocator.data), else unchanged when the
             page is identical in both images.
  exe        helldivers2.exe .text is identical in 27243501 (maps/diff/pages-exe.json): exe values and witnesses are
             only checked, never rewritten.

python3 -I shift_port.py <tree>            analysis -> port-map.json
python3 -I shift_port.py <tree> --apply    rewrites the tree (counts in apply-receipt.json)
"""
import collections, json, os, re, struct, sys
from pathlib import Path

sys.path.insert(0, os.environ["HD2_UPDATE_SCRIPTS"])  # the update toolkit (migrate_rvas, prooflib, relocate); not in this repo
import migrate_rvas as M  # noqa: E402
import prooflib as P  # noqa: E402
import relocate as RL  # noqa: E402

HERE = Path(__file__).resolve().parent
B = HERE.parents[2]
ROOT = Path(sys.argv[1])
APPLY = "--apply" in sys.argv
OLD = {"game": M.Image(str(B / "26926980/runtime/images/game-26926980.dll")),
       "exe": M.Image(str(B / "26926980/runtime/images/exe-26926980.bin"))}
NEW = {"game": M.Image(str(B / "27243501/capture/game-6b1875f4.merged.bin")),
       "exe": M.Image(str(B / "27243501/capture/helldivers2-6b18354f.merged.bin"))}
R = {m: RL.Relocator(OLD[m], NEW[m], m) for m in OLD}
SIZE = {"game": 0x356E000, "exe": 0x2A07000}


def sections(img):
    d = img.data
    pe = struct.unpack_from("<I", d, 0x3C)[0]
    n, opt = struct.unpack_from("<H", d, pe + 6)[0], struct.unpack_from("<H", d, pe + 20)[0]
    out, s = [], pe + 24 + opt
    for _ in range(n):
        name = d[s:s + 8].rstrip(b"\0").decode()
        vs, va = struct.unpack_from("<II", d, s + 8)
        out.append((name, va, va + vs))
        s += 40
    return out


SECTIONS = sections(OLD["game"])


def section_of(rva):
    return next((n for n, a, b in SECTIONS if a <= rva < b), None)


RUNS = []
for line in (B / "27243501/maps/diff/game-text-shift-runs.txt").read_text().splitlines():
    m = re.match(r"(0x[0-9a-f]+)-(0x[0-9a-f]+)\s+new-old ([+-]0x[0-9a-f]+)", line)
    if m:
        RUNS.append((int(m.group(1), 16), int(m.group(2), 16), int(m.group(3), 16)))


def run_delta(rva):
    """The shift run holding rva; between two runs with one delta, that delta; else None."""
    for a, b, d in RUNS:
        if a <= rva < b:
            return d
    for (a1, b1, d1), (a2, b2, d2) in zip(RUNS, RUNS[1:]):
        if b1 <= rva < a2 and d1 == d2:
            return d1
    return None


def delta_for(rva):
    d = run_delta(rva)
    return d if d is not None else (R["game"].hints(rva) or [0])[0]


def predict_bytes(old, new, want):
    """Call/jump rel32 and RIP displacements re-aimed at each target's own delta (a target in another block moves
    differently from the witness)."""
    from capstone import CS_GRP_CALL, CS_GRP_JUMP
    from capstone.x86 import X86_OP_MEM, X86_REG_RIP
    out = bytearray(want)
    for ins in M.cs.disasm(bytes(want), old):
        o = ins.address - old
        fields = []
        if ins.disp_offset and any(op.type == X86_OP_MEM and op.mem.base == X86_REG_RIP for op in ins.operands):  # RIP disp is always 32 bits (capstone reports 2 for some SSE forms)
            fields.append(ins.disp_offset)
        if (ins.group(CS_GRP_CALL) or ins.group(CS_GRP_JUMP)) and ins.imm_size == 4:
            fields.append(ins.imm_offset)
        for f in fields:
            if o + f + 4 > len(want):
                continue
            end = ins.address + ins.size
            rel = int.from_bytes(want[o + f:o + f + 4], "little", signed=True)
            target = end + rel
            td = delta_for(target) if section_of(target) == ".text" else value_delta(target)
            if td is None:
                UNKNOWN_TARGETS.add(target)
                td = 0
            nrel = (target + td) - (end + (new - old))
            out[o + f:o + f + 4] = (nrel & 0xFFFFFFFF).to_bytes(4, "little")
    return bytes(out)


DATA_CACHE = {}
UNKNOWN_TARGETS = set()


def value_delta(rva):
    """Delta of a .rdata/.data address: Relocator.data when it proves one; 0 when its page reads the same in both
    images (or neither has it); else None (unknown)."""
    if rva in DATA_CACHE:
        return DATA_CACHE[rva][0]
    state, new, how = R["game"].data(rva)
    if state == "proven":
        DATA_CACHE[rva] = (new - rva, how)
    elif state == "weak" and new == rva:
        DATA_CACHE[rva] = (0, "did not move: " + how)
    else:
        page = rva - rva % 0x1000
        o, n = OLD["game"], NEW["game"]
        if not P.readable(o, page, 0x1000) or not P.readable(n, page, 0x1000) or \
                o.data[page:page + 0x1000] == n.data[page:page + 0x1000]:
            DATA_CACHE[rva] = (0, "page unchanged (%s)" % how)
        else:
            DATA_CACHE[rva] = (None, "%s: %s" % (state, how))
    return DATA_CACHE[rva][0]


# Hand rows, each with its evidence (read from the two images):
#   0x23ee550  the float -75.0 (0xc2960000) in a sorted run of negative floats; the run is identical, 0x10 lower
#              (old 0x23ee540..0x23ee570 == new 0x23ee530..0x23ee560), as its neighbours 0x23ee334/368 moved -0x10
#   0x2187930  slot enum name table: same place; its pointers name the same strings, each +0x20 lower in .rdata
#              (old 0x2270600 -> new 0x2270620 = the capture's pointer 0x6fffefa70620 minus base 0x6fffed800000)
HAND = {}
for v, (n, how) in HAND.items():
    DATA_CACHE[v] = (n - v, how)


LIVE = {}   # (rva) -> bytes read in game at the predicted place
for log in sorted((HERE / "live").glob("predicted-bytes-*.live.log")):
    for line in log.read_text().splitlines():
        m = re.match(r"(\S+) (0x[0-9a-f]+) DIFF.* live ([0-9a-f]+)$", line)
        if m:
            LIVE[int(m.group(2), 16)] = bytes.fromhex(m.group(3))


def files(root):
    for top in ("goose_bridge_combat/src", "goose_bridge_combat/main.lua", "dll/native", "dll/tests", "tests-ported/tests", "tests-ported/compat",
                "equipment_hold_fixture.lua", "roster_observer_fixture.lua"):
        p = root / top
        if p.is_file():
            yield p
            continue
        for path in sorted(p.rglob("*")):
            if "vendor" in path.parts or "__pycache__" in path.parts or not path.is_file():
                continue
            if path.suffix in (".lua", ".cpp", ".h", ".c", ".S", ".asm", ".py"):
                yield path


NUM = re.compile(r"(?<![\w.])(0[xX][0-9A-Fa-f]+)(?![\w.])")
HEXS = re.compile(r"""(["'])((?:[0-9a-fA-F?]{2}){4,})\1""")
ESC = re.compile(r"""(["'])((?:\\\d{1,3}){4,})\1""")


def esc_bytes(text):
    return bytes(int(x) for x in re.findall(r"\\(\d{1,3})", text))


def old_matches(module, rva, hx):
    img = OLD[module]
    n = len(hx) // 2
    if rva + n > len(img.data) or not P.readable(img, rva, n):
        return False
    have = img.data[rva:rva + n].hex()
    return all(a == "?" or a == b for a, b in zip(hx, have))


# ---- survey
WIT = []
LITS = collections.defaultdict(list)    # value -> [(file, pos, text)]
for path in files(ROOT):
    rel = str(path.relative_to(ROOT))
    s = path.read_text(encoding="utf-8", errors="replace")
    nums = [(m.start(), m.group(1), int(m.group(1), 16)) for m in NUM.finditer(s)]
    for pos, text, v in nums:
        LITS[v].append((rel, pos, text))
    strings = [(m.start(2), m.end(2), m.group(2).lower(), "hex", m.group(2)) for m in HEXS.finditer(s)] + \
              [(m.start(2), m.end(2), esc_bytes(m.group(2)).hex(), "esc", m.group(2)) for m in ESC.finditer(s)]
    # spawner guards: {"game",<decimal rva>,"<hex>"} (the address is decimal there)
    for m in re.finditer(r'\{"game",(\d+),"([0-9a-f]+)"\}', s):
        v, hx = int(m.group(1)), m.group(2)
        if old_matches("game", v, hx):
            WIT.append(dict(file=rel, start=m.start(), end=m.end(), form="guard", raw=m.group(0), hx=hx, module="game", old=v))
    guards = [(w["start"], w["end"]) for w in WIT if w["file"] == rel and w["form"] == "guard"]
    for a, b, hx, form, raw in strings:
        if any(ga <= a and b <= gb for ga, gb in guards):
            continue
        if len(set(hx.replace("?", ""))) < 3:
            continue
        near = sorted((n for n in nums if abs(n[0] - a) < 600 and 0x1000 <= n[2] < SIZE["game"]), key=lambda n: abs(n[0] - a))
        for npos, text, v in near:
            mod = next((m for m in ("game", "exe") if v < SIZE[m] and old_matches(m, v, hx)), None)
            if mod:
                WIT.append(dict(file=rel, start=a, end=b, form=form, raw=raw, hx=hx, module=mod, old=v))
                break

# ---- witnesses
report = {"witnesses": [], "values": [], "problems": [], "unclassified": []}
moves = {}
for w in sorted(WIT, key=lambda w: (w["module"], w["old"])):
    hx = w["hx"]
    if w["module"] == "exe":
        ok = old_matches("exe", w["old"], hx) and NEW["exe"].data[w["old"]:w["old"] + len(hx) // 2].hex() == \
            OLD["exe"].data[w["old"]:w["old"] + len(hx) // 2].hex()
        w["state"] = "exe unchanged" if ok else "exe differs"
        if not ok:
            report["problems"].append("exe witness %s %#x differs" % (w["file"], w["old"]))
        continue
    data = bytes.fromhex(hx.replace("?", "0"))
    mask = [0 if hx[2 * i] == "?" else 1 for i in range(len(data))]
    rmask = P.relocation_mask(data, w["old"])
    state, at, how = R["game"].row(w["old"], data, [a & b for a, b in zip(mask, rmask)])
    if state == "ambiguous" and section_of(w["old"]) == ".text" and run_delta(w["old"]) is not None:
        at = w["old"] + run_delta(w["old"])
        got = NEW["game"].data[at:at + len(data)]
        if all(not m or a == b for m, a, b in zip(mask, got, data)):
            state, how = "proven", "the only match at its shift run (%+#x); %s" % (at - w["old"], how)
    if state == "proven" and section_of(w["old"]) == ".text":
        w.update(state="proven", how=how, new=at)
        if P.readable(NEW["game"], at, len(data)):
            got = NEW["game"].data[at:at + len(data)].hex()
            w["new_hx"] = "".join("?" if hx[i] == "?" else got[i] for i in range(len(hx)))
    elif state == "waiting" and section_of(w["old"]) == ".text":
        d = delta_for(w["old"])
        new = w["old"] + d
        nb = predict_bytes(w["old"], new, data)
        w.update(state="predicted (uncaptured, %+#x)" % d, how=how, new=new)
        nh = nb.hex()
        w["new_hx"] = "".join("?" if hx[i] == "?" else nh[i] for i in range(len(hx)))
        if new in LIVE and len(LIVE[new]) == len(data):
            lh = LIVE[new].hex()
            w["new_hx"] = "".join("?" if hx[i] == "?" else lh[i] for i in range(len(hx)))
            w["state"] = "proven (read live at the predicted place)"
    elif section_of(w["old"]) != ".text":
        d = value_delta(w["old"])
        if d is None:
            w.update(state="unresolved", how=DATA_CACHE[w["old"]][1])
        else:
            new = w["old"] + d
            w.update(state="data", how=DATA_CACHE[w["old"]][1], new=new)
            if P.readable(NEW["game"], new, len(data)):
                got = NEW["game"].data[new:new + len(data)].hex()
                w["new_hx"] = "".join("?" if hx[i] == "?" else got[i] for i in range(len(hx)))
    else:
        w.update(state=state, how=how)
        report["problems"].append("witness %s %#x: %s (%s)" % (w["file"], w["old"], state, how))
    if w.get("new") is not None and w["new"] != w["old"]:
        prev = moves.setdefault(w["old"], w["new"])
        if prev != w["new"]:
            report["problems"].append("witness %#x moves to both %#x and %#x" % (w["old"], prev, w["new"]))

# ---- values: every game literal that names a place in the old map
known = set()
OB = B / "26926980/maps/bridge"
for r in json.load(open(OB / "overrides.json"))["game"]:
    known.add(int(r["new"], 16))
for r in json.load(open(OB / "resolved-game.json")):
    if r.get("new"):
        known.add(int(r["new"], 16))
for r in json.load(open(OB / "witnesses.json")):
    if r.get("module") == "game" and r.get("new_rva"):
        known.add(int(r["new_rva"]))
for w in WIT:
    if w["module"] == "game":
        known.add(w["old"])
for v in sorted(known):
    if v in moves or v not in LITS:
        continue
    sec = section_of(v)
    if sec == ".text":
        state, new, how = R["game"].code(v)
        if state != "proven":
            d = run_delta(v)
            if d is not None:
                state, new, how = "predicted", v + d, "shift run %+#x (%s)" % (d, how)
    elif sec in (".rdata", ".data", "_RDATA"):
        d = value_delta(v)
        state, new, how = ("proven", v + d, DATA_CACHE[v][1]) if d is not None else ("unresolved", None, DATA_CACHE[v][1])
    else:
        state, new, how = "outside", None, sec
    report["values"].append({"old": hex(v), "new": hex(new) if new is not None else None, "section": sec,
                             "state": state, "how": how, "uses": len(LITS[v])})
    if new is not None and new != v and state in ("proven", "predicted"):
        moves[v] = new
    elif state not in ("proven", "predicted"):
        report["problems"].append("value %#x (%s): %s (%s)" % (v, sec, state, how))

# literals in game .text range that are not known places: listed for review, never rewritten
for v, uses in sorted(LITS.items()):
    if v in known or v < 0x100000 or v >= SIZE["game"] or section_of(v) != ".text":
        continue
    report["unclassified"].append({"value": hex(v), "uses": ["%s" % u[0] for u in uses[:4]]})

for w in WIT:
    report["witnesses"].append({k: (hex(v) if k in ("old", "new") and isinstance(v, int) else v)
                                for k, v in w.items() if k not in ("raw",)})
(HERE / "port-map.json").write_text(json.dumps(report, indent=1) + "\n")
print("witnesses", dict(collections.Counter(w["state"] for w in WIT)))
print("values", dict(collections.Counter(v["state"] for v in report["values"])), "moved", len(moves))
print("unclassified .text literals", len(report["unclassified"]))
for p in report["problems"]:
    print("  problem:", p)

# ---- apply
if APPLY:
    edits = collections.Counter()
    by_file = collections.defaultdict(list)
    for w in WIT:
        if "--guards-only" in sys.argv and w["form"] != "guard":
            continue
        if w["module"] == "game" and w.get("new_hx") and (w["new_hx"] != w["hx"] or w.get("new", w["old"]) != w["old"]):
            if w["form"] == "guard":
                text = '{"game",%d,"%s"}' % (w["new"], w["new_hx"])
            elif w["form"] == "hex":
                text = w["new_hx"] if w["raw"].islower() or not w["raw"].isupper() else w["new_hx"].upper()
            else:
                text = "".join("\\%d" % b for b in bytes.fromhex(w["new_hx"]))
            by_file[w["file"]].append((w["start"], w["end"], text))
    for path in files(ROOT):
        rel = str(path.relative_to(ROOT))
        if os.environ.get("PORT_ONLY") and not rel.startswith(os.environ["PORT_ONLY"]):
            continue
        s = path.read_text(encoding="utf-8", errors="replace")
        spans = sorted(set(by_file.get(rel, [])), reverse=True)
        out = s
        for a, b, text in spans:      # witness strings first, back to front
            out = out[:a] + text + out[b:]
            edits[rel + " witness"] += 1

        def sub(m):
            v = int(m.group(1), 16)
            if v not in moves:
                return m.group(0)
            t = m.group(1)
            digits = t[2:]
            new = "%x" % moves[v]
            if digits.isupper() or (any(c.isalpha() for c in digits) and digits.upper() == digits):
                new = new.upper()
            edits[rel + " literal"] += 1
            return t[:2] + new
        if "--guards-only" not in sys.argv:
            out = NUM.sub(sub, out)
        if out != s:
            path.write_text(out, encoding="utf-8")
    (HERE / "apply-receipt.json").write_text(json.dumps(dict(edits), indent=1, sort_keys=True) + "\n")
    print("applied", sum(edits.values()), "edits in", len({k.rsplit(' ', 1)[0] for k in edits}), "files")
