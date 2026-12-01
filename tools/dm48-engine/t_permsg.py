"""The control cost of one MIDI message, timed inside Pd: 20 000 bends, breaths or timbre CCs (8 channels, 8 held
notes) sent in a tight loop ([until]) and timed with [realtime], 7 times each, the quickest kept, minus the same loop
sending to nobody. Audio off. Far steadier than timing a run from outside (+-0.05 us on x86).

Usage: python3 t_permsg.py ["../DM48 Engine" ...]   (from tools/dm48-engine)
   ENG=steel  the engine;  ENTRY=eng-in (MIDI in, the default) / eng-live (after the arp) / eng-proc (the voices'
   side: after the looper's recording tap and the monitor)
-> microseconds per message on this machine (the Organelle's CM3: roughly 10-15x)."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import run, eng_knob
N = 20000
KINDS = {"bend": "1 $1 $2 0", "breath": "4 $1 11 $2", "timbre": "4 $1 74 $2", "nothing": "9 $1 $2"}
def bench(c):
    r = c.obj("r h-bench", 900, 600)                 # 'kind-index'
    t = c.obj("t b b b", 900, 625)
    c.c(r, 0, t, 0)
    rt = c.obj("realtime", 900, 650)
    c.c(t, 2, rt, 0)
    u = c.obj("until", 1000, 650)
    nm_ = c.msg(str(N), 1000, 640)
    c.c(nm_, 0, u, 0)
    c.c(t, 1, nm_, 0)
    i = c.obj("f 0", 1000, 675); inc = c.obj("+ 1", 1050, 675)
    c.c(u, 0, i, 0); c.c(i, 0, inc, 0); c.c(inc, 0, i, 1)
    ex = c.obj("expr 2 + $f1 % 8; if($f1 % 2, 8192 + $f1 % 900, 30 + $f1 % 90)", 1000, 700)   # ch 2..9, a value
    c.c(i, 0, ex, 0)
    pk = c.obj("pack 0 0", 1000, 725); c.c(ex, 1, pk, 1); c.c(ex, 0, pk, 0)
    kind = c.obj("r h-kind", 1200, 600)
    for k, (nm, fmt) in enumerate(KINDS.items()):
        sp = c.obj("spigot", 1000 + k * 120, 750)
        c.c(pk, 0, sp, 0)
        eq = c.obj(f"== {k}", 1200 + k * 40, 625)
        c.c(kind, 0, eq, 0)
        c.c(eq, 0, sp, 1)
        m_ = c.msg(fmt, 1000 + k * 120, 775)
        c.c(sp, 0, m_, 0)
        c.c(m_, 0, c.obj(("s " + os.environ.get("ENTRY", "eng-in")) if nm != "nothing" else "s h-null", 1000 + k * 120, 800), 0)
    c.c(t, 0, rt, 1)
    c.c(rt, 0, c.obj("print BENCH", 900, 700), 0)
def us(P, eng="halo", reps=7):
    ev = [(100, "notesRaw 69 100"), (150, "notesRaw 69 0"), (200, f"knob1 {eng_knob(eng)}"), (500, "notesRaw 60 100"), (550, "notesRaw 60 0")]
    for v in range(8):
        ev += [(1000 + v, f"eng-in 0 {2 + v} {48 + 3 * v} 100"), (1010 + v, f"eng-in 4 {2 + v} 11 90")]
    t = 2000; order = []
    for rep in range(reps):
        for k, nm in enumerate(KINDS):
            ev += [(t, f"h-kind {k}"), (t + 1, "h-bench bang")]; order.append(nm); t += 200
    log = run(P, ev + [(t + 200, "knob1 0.1")], extra=bench, record=False, dsp=False, timeout=900)
    vals = [float(l.split()[-1]) for l in log.splitlines() if l.startswith("BENCH:")]
    res = {}
    for nm, v in zip(order, vals): res[nm] = min(res.get(nm, 1e9), v)
    base = res.pop("nothing")
    return {k: 1000 * (v - base) / N for k, v in res.items()}
eng = os.environ.get("ENG", "halo")
for P in sys.argv[1:] or ["../DM48 Engine"]:
    r = us(P, eng)
    print(f"{os.path.basename(P):12s} {eng}: " + "  ".join(f"{k} {v:.2f} us" for k, v in r.items()), flush=True)
