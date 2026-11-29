"""The cost of MPE messages: 8 held notes, each channel sending pitch bend and breath every 5 ms (1600 bends and
1600 breaths a second - a DM48X played expressively), against the same notes held still.

Usage: python3 t_mpe.py ["../DM48 Engine" [minutes [engine]]]   (from tools/dm48-engine)
Prints the CPU (Pd's CPU time, best of 3 runs, % of one core here) moving and still, and the difference: the
control-rate cost of the messages (every voice filters every message; the voice's engine follows it). Then the
same with audio off: the control-rate work alone, without the DSP's noise - the steadier number."""
import os, sys, math, resource
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import run, eng_knob, ENGINE_NAMES


def events(minutes, engine, moving):
    end = int(minutes * 60000) + 500
    ev = [(100, "notesRaw 69 100"), (150, "notesRaw 69 0"), (200, f"knob1 {eng_knob(engine)}"),
          (500, "notesRaw 60 100"), (550, "notesRaw 60 0")]
    for v in range(8):
        ev += [(1000 + v, f"eng-in 0 {2 + v} {48 + 3 * v} 100"), (1010 + v, f"eng-in 4 {2 + v} 11 90")]
    if moving:
        for t in range(1100, end - 500, 5):
            for v in range(8):
                ev.append((t, f"eng-in 1 {2 + v} {8192 + int(600 * math.sin(t / 200 + v))} 0"))
                ev.append((t, f"eng-in 4 {2 + v} 11 {70 + int(40 * math.sin(t / 300 + v))}"))
    ev.append((end, "knob1 0.1"))
    return ev


def cpu(patchdir, minutes, engine, moving, tries=3, dsp=True):
    """Pd's CPU time (user + system, getrusage of the child) over the run, as % of the simulated time; the best of
    `tries` runs (this machine's noise only adds). Start-up is in both, so it cancels in moving - still."""
    best = None
    for _ in range(tries):
        r0 = resource.getrusage(resource.RUSAGE_CHILDREN)
        run(patchdir, events(minutes, engine, moving), record=False, timeout=int(minutes * 600 + 300), dsp=dsp)
        r1 = resource.getrusage(resource.RUSAGE_CHILDREN)
        t = r1.ru_utime + r1.ru_stime - r0.ru_utime - r0.ru_stime
        best = t if best is None else min(best, t)
    return 100 * best / (minutes * 60)


if __name__ == "__main__":
    P = sys.argv[1] if len(sys.argv) > 1 else "../DM48 Engine"
    mins = float(sys.argv[2]) if len(sys.argv) > 2 else 4
    eng = sys.argv[3] if len(sys.argv) > 3 else "halo"
    still, moving = cpu(P, mins, eng, False), cpu(P, mins, eng, True)
    print(f"{eng}: still {still:.2f} %   moving {moving:.2f} %   messages cost {moving - still:.2f} % of one core here")
    # the messages alone, audio off (no DSP noise): control-rate work only
    still, moving = cpu(P, mins, eng, False, dsp=False), cpu(P, mins, eng, True, dsp=False)
    print(f"{eng}: audio off: still {still:.2f} %   moving {moving:.2f} %   messages cost {moving - still:.2f} %")
