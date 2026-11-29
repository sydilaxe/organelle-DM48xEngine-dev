"""A long session with everything playing, timed per simulated minute (does anything pile up?).

Usage: python3 t_long.py ["../DM48 Engine" [minutes [engine]]]   (from tools/dm48-engine; ~2 s of real time per
simulated minute on x86)
       python3 t_long.py --fast ["../DM48 Engine" [minutes]]   the fast-note stress (below)

What plays, the whole time: a MIDI loop of a 4-note chord with moving breath (re-struck every pass), 4 more live
voices each starting a new note every 1.5 s with moving breath, the audio loop playing (recorded, overdubbed once
pitched down, then played), delay and reverb at their default levels (on), and six freeze layers held, one more
tapped every minute (the 7 buffers rotate).

Each simulated minute is timed with [cputime] (Pd's own CPU time; [realtime] works too, but on a busy machine it
swings by a factor of 3). A load that climbs from minute to minute is a leak - a queue that grows, as messages sent
into switched-off [vline~]s did here and in Amble Lite (its CPU doubled in 25 minutes) - not a constant cost.
Prints one line per minute and the trend; exit 1 if the last third of the session costs 25 % more than the first.

The fast-note stress (--fast): audio off, 8 channels each struck every 160 ms (50 notes a second): the control-rate
side of a leak, magnified. Before the engines' inputs were gated, every note queued 3 segments in each voice's
switched-off Glint [vline~]s, and each minute cost more than the last (490 -> 1410 ms in 6 minutes)."""
import os, sys, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import run, eng_knob, ENGINE_NAMES

LIVE_NOTES = (62, 65, 69, 72, 74, 77, 79, 81, 84, 76, 71, 67)


def events(minutes, engine):
    end = int(minutes * 60000) + 500
    ev = [(100, "notesRaw 69 100"), (150, "notesRaw 69 0"), (200, f"knob1 {eng_knob(engine)}"),
          (500, "notesRaw 60 100"), (550, "notesRaw 60 0")]                                            # PLAY page
    ev += [(2000, "aux 1"), (2050, "aux 0")]                                  # MIDI loop: record
    for v, n in enumerate((45, 52, 57, 64)):
        ev += [(2100 + v, f"eng-in 0 {2 + v} {n} 100"), (5800 + v, f"eng-in 0 {2 + v} {n} 0")]
    for t in range(2150, 5800, 90):
        for v in range(4):
            ev.append((t + v, f"eng-in 4 {2 + v} 11 {60 + int(40 * math.sin(t / 400 + v))}"))
    ev += [(6000, "aux 1"), (6050, "aux 0")]                                  # MIDI loop: play (loops on)
    # the audio loop: record 4 s, play, overdub pitched down, back to play
    for t in (7000, 11000, 12000):
        ev += [(t, "notesRaw 81 100"), (t + 60, "notesRaw 81 0")]
    ev += [(13000, "notesRaw 81 100"), (13030, "knob2 0.5"), (13050, "knob2 0.4"), (13100, "notesRaw 81 0")]
    ev += [(20000, "notesRaw 81 100"), (20060, "notesRaw 81 0")]
    # 4 live voices: a new note every 1.5 s each, breath moving
    k = 0
    for t in range(6500, end - 1000, 1500):
        for v in range(4):
            ch = 6 + v
            n = LIVE_NOTES[(k + 3 * v) % len(LIVE_NOTES)]
            ev += [(t + 40 * v, f"eng-in 0 {ch} {n} 100"), (t + 40 * v + 1300, f"eng-in 0 {ch} {n} 0")]
        k += 1
    for t in range(6550, end - 1000, 90):
        for v in range(4):
            ev.append((t + v, f"eng-in 4 {6 + v} 11 {55 + int(45 * math.sin(t / 300 + v * 1.3))}"))
    # freeze (high C): six layers stacked at the start, then a tap every minute (the oldest fades: they rotate)
    for t in list(range(25000, 37000, 2000)) + list(range(60000, end - 1000, 60000)):
        ev += [(t, "notesRaw 72 100"), (t + 60, "notesRaw 72 0")]
    ev.append((end, "knob3 0.4"))
    return ev


def clock(c, timer="realtime"):
    """[realtime] (or [cputime]: Pd's own CPU time, steadier on a busy machine) read and restarted every simulated
    minute -> 'RT ms'"""
    met = c.obj("metro 60000", 900, 700)
    c.c(c.obj("loadbang", 900, 680), 0, met, 0)
    rt = c.obj(timer, 900, 760)
    tb = c.obj("t b b", 900, 730)
    c.c(met, 0, tb, 0)
    c.c(tb, 0, rt, 0)
    c.c(tb, 1, rt, 1)
    c.c(rt, 0, c.obj("print RT", 900, 790), 0)


def cpuclock(c):
    clock(c, "cputime")


def measure(patchdir, minutes=26, engine=None):
    """-> (list of ms per simulated minute (the first, start-up, dropped), errors)"""
    engine = engine or ENGINE_NAMES[0]
    log = run(patchdir, events(minutes, engine), extra=cpuclock, record=False, timeout=int(minutes * 60 + 300))
    rts = [float(l.split()[-1]) for l in log.splitlines() if l.startswith("RT:")][1:]
    errs = [l for l in log.splitlines() if "error" in l.lower()][:3]
    return rts, errs


def fast_events(minutes, engine="halo"):
    ev = [(100, "notesRaw 69 100"), (150, "notesRaw 69 0"), (200, f"knob1 {eng_knob(engine)}")]
    for t in range(1000, int(minutes * 60000), 20):
        v, n = (t // 20) % 8, 48 + (t // 160) % 24
        ev += [(t, f"eng-in 0 {2 + v} {n} 100"), (t + 15, f"eng-in 0 {2 + v} {n} 0")]
    return ev + [(int(minutes * 60000) + 500, "knob3 0.2")]


def fast(patchdir, minutes=6):
    """the fast-note stress (audio off) -> ms of CPU per simulated minute (the first, start-up, dropped)"""
    log = run(patchdir, fast_events(minutes), extra=cpuclock, record=False, dsp=False, timeout=int(minutes * 60 + 300))
    return [float(l.split()[-1]) for l in log.splitlines() if l.startswith("RT:")][1:]


def trend(rts):
    """the first third of the session vs the last third, each its quietest minute (a busy machine only adds time:
    the minimum is the steadiest estimate), and the least-squares slope in % of the first third per 10 minutes"""
    n = len(rts)
    k = max(1, n // 3)
    first, last = min(rts[:k]), min(rts[-k:])
    xm = (n - 1) / 2
    ym = sum(rts) / n
    slope = sum((i - xm) * (y - ym) for i, y in enumerate(rts)) / max(1e-9, sum((i - xm) ** 2 for i in range(n)))
    return first, last, 100 * slope * 10 / max(first, 1e-9)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--fast"]:
        P = sys.argv[2] if len(sys.argv) > 2 else "../DM48 Engine"
        rts = fast(P, float(sys.argv[3]) if len(sys.argv) > 3 else 6)
        print("ms of CPU per minute:", " ".join(f"{r:.0f}" for r in rts))
        first, last, sl = trend(rts)
        print(f"first third {first:.0f} ms, last third {last:.0f} ms, trend {sl:+.1f} % per 10 min")
        sys.exit(0 if rts and last < first * 1.5 else 1)
    P = sys.argv[1] if len(sys.argv) > 1 else "../DM48 Engine"
    mins = float(sys.argv[2]) if len(sys.argv) > 2 else 26
    eng = sys.argv[3] if len(sys.argv) > 3 else None
    rts, errs = measure(P, mins, eng)
    for i, r in enumerate(rts):
        print(f"minute {i + 2:3d}: {r:8.0f} ms real time = {r / 600:5.2f} % of one core here")
    first, last, sl = trend(rts)
    print(f"first third: {first / 600:.2f} %   last third: {last / 600:.2f} %   trend {sl:+.1f} % per 10 min"
          f"   errors: {errs or 'none'}")
    sys.exit(0 if rts and last < first * 1.25 and not errs else 1)
