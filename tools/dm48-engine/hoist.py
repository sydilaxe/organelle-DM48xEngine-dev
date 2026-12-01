"""Hoist each engine's voice-independent signal work out of its voices.

An engine runs once per voice (8). Part of its top level depends only on signals every voice shares - the knob
signals eng-p1~..p4~, eng-bamt~, eng-body~, eng-vib, eng-sawk - and constants: e.g. 1 - p4, or a cutoff made from a
knob. All 8 voices computed it, the same samples 8 times. run() takes that part out of each generated engine file
(at the end of the build) and keeps it in HOISTED; sec_rest.audio() computes it once, in a subpatch of the effects
fed by the very objects that send the shared signals, switched on only while that engine runs (selected, or fading
out), and sends the results to the voices with [s~ eng-h<index>-<k>]; the engine reads them with [r~ ...].

Exact: the moved objects are the same objects on the same samples; the voices read the results through s~ / r~ from
the same pass of the effects subpatch as the shared signals themselves, so in the same block, whatever order Pd runs
the subpatches in. Only stateless objects move (arithmetic, clip~, wrap~, mtof~ ...: same input, same output); never
anything with a state or a per-voice input (line~, osc~, filters, delays, noise~ ...), never anything inside a
subpatch (control blocks run at another rate; mode subpatches switch on their own)."""
import os
import re

# the shared signals and the names engines read them by (\$1 = the engine's argument, "eng")
SHARED = {"\\$1-p1~": "p1", "\\$1-p2~": "p2", "\\$1-p3~": "p3", "\\$1-p4~": "p4", "eng-p1~": "p1", "eng-p2~": "p2",
          "eng-p3~": "p3", "eng-p4~": "p4", "eng-bamt~": "bamt", "eng-body~": "body", "eng-vib": "vib",
          "eng-sawk": "sawk"}
# stateless signal objects: the same input samples always give the same output samples
STATELESS = {"*~", "+~", "-~", "/~", "max~", "min~", "clip~", "wrap~", "abs~", "sqrt~", "rsqrt~", "mtof~", "ftom~",
             "exp~", "pow~", "log~", "dbtorms~", "rmstodb~", "dbtopow~", "powtodb~", "cos~", "sig~"}
HOISTED = []          # (engine index, engine name, objs, conns, inputs {root name: local index}, outputs [(local, outlet)])


def _records(text):
    """the file's lines -> (header, [top-level records], [connections]); a record is (kind, lines): 'obj' (one
    numbered object line) or 'sub' (a subpatch block, numbered at its restore)"""
    lines = [l for l in text.split(";\n") if l.strip()]
    header, recs, conns, depth, block = lines[0], [], [], 0, []
    for l in lines[1:]:
        s = l.strip()
        if s.startswith("#N canvas"):
            depth += 1
            block.append(l)
            continue
        if depth:
            block.append(l)
            if s.startswith("#X restore"):
                depth -= 1
                if depth == 0:
                    recs.append(("sub", block))
                    block = []
            continue
        if s.startswith("#X connect"):
            conns.append(tuple(map(int, s.split()[2:6])))
        elif s.startswith(("#X obj", "#X msg", "#X text", "#X floatatom", "#X symbolatom")):
            recs.append(("obj", [l]))
        else:
            recs.append(("other", [l]))         # (not numbered)
    return header, recs, conns


def _text(rec):
    w = rec[1][0].split()
    return " ".join(w[4:]) if rec[0] == "obj" and w[1] == "obj" else None


def run(engines_dir, names):
    """rewrite every engine file in names (sorted: index = ENGINE knob position); fill HOISTED"""
    HOISTED.clear()
    for idx, name in enumerate(names):
        path = os.path.join(engines_dir, name + ".pd")
        header, recs, conns = _records(open(path).read())
        numbered = [r for r in recs if r[0] in ("obj", "sub")]
        texts = [_text(r) for r in numbered]
        ins, outs = {}, {}
        for a, ao, b, bi in conns:
            ins.setdefault(b, []).append((a, ao, bi))
            outs.setdefault(a, []).append((ao, b, bi))
        roots = {i for i, t in enumerate(texts) if t and t.startswith("r~ ") and t[3:] in SHARED}
        consts = {i for i, t in enumerate(texts) if t and t.split()[0] == "sig~" and i not in ins and len(t.split()) == 2}
        indep = set(roots) | consts
        changed = True
        while changed:
            changed = False
            for i, t in enumerate(texts):
                if i in indep or not t or t.split()[0] not in STATELESS or i not in ins:
                    continue
                if all(a in indep for a, _, _ in ins[i]):
                    indep.add(i)
                    changed = True
        moved = sorted(indep - roots - {i for i in consts if all(b not in indep for _, b, _ in outs.get(i, []))})
        moved = [i for i in moved if i not in roots]
        if not [i for i in moved if i not in consts]:
            continue
        mset = set(moved)
        # what the rest of the engine takes from them: each such (object, outlet) becomes an r~
        front = sorted({(a, ao) for a, ao, b, bi in conns if a in mset and b not in mset})
        # the hoisted part: its objects, numbered locally; the roots it needs become inputs
        local, objs, lconns, inputs = {}, [], [], {}
        for i in moved:
            local[i] = len(objs)
            objs.append(texts[i])
        for a, ao, b, bi in conns:
            if b in mset:
                if a in mset:
                    lconns.append((local[a], ao, local[b], bi))
                elif a in roots:
                    nm = SHARED[texts[a][3:]]
                    if nm not in inputs:
                        inputs[nm] = len(objs)
                        objs.append(None)            # (an input: filled in by sec_rest)
                    lconns.append((inputs[nm], 0, local[b], bi))
                else:
                    raise RuntimeError(f"{name}: hoisted object {texts[b]} has a per-voice input")
        HOISTED.append((idx, name, objs, lconns, inputs, [(local[a], ao) for a, ao in front]))
        # the engine: the moved objects out, an r~ for each result in their place, unused roots out
        keep = [i for i in range(len(numbered)) if i not in mset]
        newi = {i: k for k, i in enumerate(keep)}
        new_recs, n = [], 0
        for r in recs:
            if r[0] in ("obj", "sub"):
                if n in mset:
                    n += 1
                    continue
                n += 1
            new_recs.append(r)
        rcv = {}
        for k, (a, ao) in enumerate(front):
            rcv[(a, ao)] = len(keep) + k
            new_recs.append(("obj", [f"#X obj {900 + 80 * k} 20 r~ eng-h{idx}-{k}"]))
        new_conns = []
        for a, ao, b, bi in conns:
            if b in mset:
                continue
            if a in mset:
                new_conns.append((rcv[(a, ao)], 0, newi[b], bi))
            else:
                new_conns.append((newi[a], ao, newi[b], bi))
        # roots no longer used: out too (rebuild once more without them)
        used = {a for a, _, _, _ in new_conns}
        dead = {newi[i] for i in roots if i in newi and newi[i] not in used}
        if dead:
            order = [k for k in range(len(keep) + len(front)) if k not in dead]
            ren = {k: j for j, k in enumerate(order)}
            nrecs, n = [], 0
            for r in new_recs:
                if r[0] in ("obj", "sub"):
                    if n in dead:
                        n += 1
                        continue
                    n += 1
                nrecs.append(r)
            new_recs = nrecs
            new_conns = [(ren[a], ao, ren[b], bi) for a, ao, b, bi in new_conns]
        out = [header] + [l for r in new_recs for l in r[1]] + [f"#X connect {a} {ao} {b} {bi}" for a, ao, b, bi in new_conns]
        open(path, "w").write(";\n".join(out) + ";\n")
