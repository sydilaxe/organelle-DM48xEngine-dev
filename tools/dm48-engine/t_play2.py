"""PLAY2 (hold low C + turn knobs 1-4 = engine parameters 5-8): every engine, each parameter at 0 and 1.
Checks: the page shows while held and the page before comes back on release; every setting sounds (no silence,
no blow-up); each parameter changes the sound. Run from tools/dm48-engine with the patch in ../DM48 Engine."""
import sys, warnings, numpy as np
warnings.filterwarnings("ignore"); sys.path.insert(0, '.')
from harness import run, audio, eng_knob, ENGINE_NAMES as names
P = sys.argv[1] if len(sys.argv) > 1 else "../DM48 Engine"; sr = 44100
bad = []
only = sys.argv[2:] or names
for name in only:
    ev = [(100, "notesRaw 69 100"), (150, "notesRaw 69 0"), (200, "knob1 0.99"), (300, f"knob1 {eng_knob(name)}"),
          (900, "notesRaw 66 100"), (950, "notesRaw 66 0"),            # VOICE page: release on PLAY2 goes back here
          (1100, "knob1 0.5"), (1110, "knob2 0.5"), (1120, "knob3 0.5"), (1130, "knob4 0.5")]   # knobs at the centre
    t, segs = 1500, []
    ev.append((t, "notesRaw 60 100"))                             # hold low C
    def note(t):
        ev.extend([(t, "eng-in 0 2 57 100"), (t + 1, "eng-in 4 2 11 90"), (t + 900, "eng-in 0 2 57 0")])
    note(t + 100); segs.append(("default", t + 400, t + 900)); t += 1300
    for k in range(1, 5):
        for v in (0.0, 1.0):
            ev.append((t, f"knob{k} {v}")); note(t + 100); segs.append((f"p{k + 4}={v:g}", t + 400, t + 900)); t += 1300
        ev.append((t, f"knob{k} 0.5")); t += 100                 # (back to the default: 0.5 .. relative pickup)
    ev.append((t, "notesRaw 60 0"))
    log = run(P, ev, extra_prints=["eng-page"], timeout=300)
    x = audio(P).mean(1)
    pages = [l.split(":")[1].strip() for l in log.splitlines() if l.startswith("eng-page")]
    rows = [l for l in log.splitlines() if l.startswith("screenLine") and "PLAY2" in l]
    ok_page = "10" in pages and pages[-1] == "7"
    def seg(a, b): return x[int(a / 1000 * sr):int(b / 1000 * sr)]
    ref = seg(*segs[0][1:])
    spec = lambda s: np.abs(np.fft.rfft(s * np.hanning(len(s))))
    out = []
    for lbl, a, b in segs:
        s = seg(a, b); lv = 20 * np.log10(np.sqrt((s ** 2).mean()) + 1e-9); pk = np.abs(s).max()
        ch = np.abs(spec(s) - spec(ref)).sum() / spec(ref).sum()
        out.append(f"{lbl} {lv:5.1f}dB/{ch:4.2f}")
        if not (lv > -45 and pk < 0.99):
            bad.append(f"{name} {lbl}: {lv:.1f} dB peak {pk:.2f}")
    for k in range(5, 9):                                          # each parameter must change the sound somewhere
        if max(float(o.split("/")[1]) for o in out if o.startswith(f"p{k}=")) < 0.02:
            bad.append(f"{name} p{k}: no change")
    if not ok_page:
        bad.append(f"{name}: pages {pages[-4:]}")
    print(f"{name:7s} page {'ok' if ok_page else 'BAD'} {rows[:1]}  " + "  ".join(out), flush=True)
print("\nPLAY2:", "all ok" if not bad else "PROBLEMS\n  " + "\n  ".join(bad))
