"""Automated checks for DM48 Engine (used by the release workflow).

Runs the patch offline in Pure Data (pd -batch) with scripted input and asserts on the results.
Usage:  python3 ci_check.py "../DM48 Engine"      exit code 0 = all checks passed
"""
import os
import subprocess
import sys
import warnings

import numpy as np

warnings.filterwarnings("ignore")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import run, audio, f0, ENGINE_NAMES  # noqa: E402

P = sys.argv[1] if len(sys.argv) > 1 else "../DM48 Engine"
SR = 44100
ENGINES = ENGINE_NAMES   # sorted, as on the ENGINE knob
NE = len(ENGINES)
HALO = (ENGINES.index("halo") + 0.5) / NE
failures = []


def check(name, ok, detail=""):
    print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}")
    if not ok:
        failures.append(name)


def errors(log):
    return [l for l in log.splitlines() if "error" in l.lower() or "couldn't create" in l]


def rms(x, a, b):
    s = x[int(a * SR):int(b * SR)]
    return float(np.sqrt((s ** 2).mean())) if len(s) else 0.0


def key(ev, t, n, hold=60):
    ev += [(t, f"notesRaw {n} 100"), (t + hold, f"notesRaw {n} 0")]


def note(ev, t, ch, n, dur, br=100):
    ev += [(t, f"eng-in 0 {ch} {n} 100"), (t + 1, f"eng-in 4 {ch} 11 {br}"), (t + dur, f"eng-in 0 {ch} {n} 0")]


def cents(fr, ref):
    return 1200 * np.log2(fr / ref) if fr > 0 else 9999


# 1. the patch loads without errors
log = run(P, [(300, "knob1 0.5")])
check("loads without errors", not errors(log), "; ".join(errors(log)[:3]))

# reference pitch of A3 with the default tuning (Halo is a clean, sine-based engine)
ref = None

# 2. every engine sounds, at the right pitch, and reacts to breath
for name in sorted(ENGINES, key=lambda n: n != "halo"):     # Halo first: it sets the reference pitch
    i = ENGINES.index(name)
    ev = [(100, "notesRaw 69 100"), (150, "notesRaw 69 0"), (200, "knob1 0.99"), (300, f"knob1 {(i + 0.5) / NE}"),
          (900, "notesRaw 60 100"), (950, "notesRaw 60 0")]
    note(ev, 1500, 2, 57, 1500, 40)
    note(ev, 3500, 2, 57, 1500, 127)
    ev.append((5500, "knob2 0.5"))
    log = run(P, ev)
    x = audio(P).mean(1)
    soft, loud = rms(x, 2.2, 2.9), rms(x, 4.2, 4.9)
    fr = f0(x[int(4.2 * SR):int(4.9 * SR)], lo=40, hi=330)
    if ref is None:
        ref = fr
    # octave-equivalent (Under plays an octave or two down)
    dev = min((cents(fr, ref) - k) for k in (0, -1200, -2400) if abs(cents(fr, ref) - k) == min(
        abs(cents(fr, ref) - kk) for kk in (0, -1200, -2400)))
    ok = not errors(log) and loud > 0.02 and loud > soft * 1.2 and abs(dev) < 30
    check(f"engine {name}", ok, f"soft {soft:.3f} loud {loud:.3f} pitch {dev:+.0f} c")

# 2b. every mode of the engines with mode knobs sounds (Hybrid: Source x Body, Doom: Chain)
def knob_to(ev, t, k, v):
    """PLAY knobs pick up relatively: push to 1, then 0, then the value"""
    ev += [(t, f"knob{k} 1.0"), (t + 5, f"knob{k} 0.0"), (t + 10, f"knob{k} {v}")]


for name, combos in (("hybrid", [(a, b) for a in range(4) for b in range(4)]), ("doom", [(a, None) for a in range(4)])):
    i = ENGINES.index(name)
    quiet = []
    for a, b in combos:
        ev = [(100, "notesRaw 69 100"), (150, "notesRaw 69 0"), (200, "knob1 0.99"), (300, f"knob1 {(i + 0.5) / NE}"),
              (900, "notesRaw 60 100"), (950, "notesRaw 60 0")]
        knob_to(ev, 1500, 1, (a + 0.5) / 4)              # after the engine switch (it restores the engine's knobs)
        if b is not None:
            knob_to(ev, 1550, 2, (b + 0.5) / 4)
        note(ev, 2000, 2, 57, 1200, 110)
        ev.append((3500, "knob3 0.3"))
        log = run(P, ev)
        lvl = rms(audio(P).mean(1), 2.5, 3.1)
        if errors(log) or not 0.03 < lvl < 0.5:
            quiet.append(f"{a}/{b}: {lvl:.3f}")
    check(f"every {name} mode sounds", not quiet, "; ".join(quiet[:4]))

# 3. a repeated note-on never leaves a voice stuck (looper clear)
ev = [(500, "eng-proc 0 18 60 100"), (501, "eng-proc 4 18 11 100"), (800, "eng-proc 0 18 60 100"),
      (1200, "eng-proc 0 18 60 0"), (1300, "eng-loop-clear bang"), (6000, "knob1 0.3")]
run(P, ev)
x = audio(P).mean(1)
check("no stuck notes after looper clear", rms(x, 5.0, 5.5) < 0.002, f"rms at 5 s {rms(x, 5.0, 5.5):.4f}")

# 3b. clearing the MIDI looper silences loop notes that are still on (first take and an overdub layer)
ev = [(500, "eng-proc 0 18 60 100"), (510, "eng-proc 0 35 64 100"), (1300, "eng-loop-clear bang"), (5000, "knob1 0.3")]
run(P, ev)
x = audio(P).mean(1)
check("MIDI looper clear silences held loop notes", rms(x, 0.9, 1.2) > 0.02 and rms(x, 4.0, 4.5) < 0.002,
      f"rms at 4 s {rms(x, 4.0, 4.5):.4f}")

# 3c. a bend sent before the MIDI loop was recorded is part of the loop (the loop plays at the live pitch)
ev = [(300, "eng-in 1 3 8400 0"), (500, "aux 1"), (550, "aux 0"), (600, "eng-in 0 3 57 100"), (601, "eng-in 4 3 11 100"),
      (1100, "eng-in 0 3 57 0"), (2000, "aux 1"), (2050, "aux 0"), (4500, "knob2 0.5")]
run(P, ev)
x = audio(P).mean(1)
live_, loop_ = f0(x[int(0.8 * SR):int(1.0 * SR)], lo=100, hi=500), f0(x[int(3.8 * SR):int(4.0 * SR)], lo=100, hi=500)
check("MIDI loop keeps a bend sent before recording", abs(cents(loop_, live_)) < 10, f"live {live_:.1f} Hz loop {loop_:.1f} Hz")

# 4. switching engines while playing: a short fade (no gap, no click), held notes keep sounding
ev = [(300, "eng-in 0 2 57 100"), (301, "eng-in 4 2 11 100"), (500, "notesRaw 69 100"), (550, "notesRaw 69 0"),
      (600, "knob1 0.79")]
for i, t in enumerate(range(1500, 9000, 1200)):
    ev.append((t, f"knob1 {((i % NE) + 0.5) / NE}"))
ev += [(9500, "eng-in 0 2 57 0"), (10000, "knob2 0.5")]
log = run(P, ev)
x = audio(P).mean(1)
lv = np.array([rms(x, t, t + 0.01) for t in np.arange(1.0, 9.4, 0.01)])
quiet = lv < 0.1 * np.median(lv)
longest = max((len(r) for r in "".join("1" if q else "0" for q in quiet).split("0")), default=0) * 10
check("engine switch while playing", not errors(log) and longest <= 60, f"longest dip {longest} ms")

# 5. MIDI looper records and plays back
ev = []
ev += [(500, "aux 1"), (550, "aux 0")]
note(ev, 600, 2, 60, 500)
ev += [(2000, "aux 1"), (2050, "aux 0"), (6000, "knob2 0.5")]
run(P, ev)
x = audio(P).mean(1)
check("MIDI looper plays back", rms(x, 3.5, 4.2) > 0.02, f"rms {rms(x, 3.5, 4.2):.3f}")

# 6. audio looper: record, play back (after the live note), overdub at 2x, undo  (delay and reverb off)
ev = []
key(ev, 200, 64)
ev += [(300, "knob3 0.5"), (310, "knob3 0"), (320, "knob4 0.5"), (330, "knob4 0")]
key(ev, 400, 60)
key(ev, 500, 81)
note(ev, 600, 2, 60, 600)
key(ev, 2500, 81)
ev += [(3000, "notesRaw 81 100"), (3030, "knob1 0.5"), (3040, "knob1 0.78"), (3080, "notesRaw 81 0")]
key(ev, 3500, 81)
note(ev, 3700, 3, 67, 300)
key(ev, 4600, 81)
ev += [(6000, "notesRaw 81 100"), (6030, "knob1 0.5"), (6040, "knob1 0.5"), (6080, "notesRaw 81 0")]
key(ev, 9000, 82)
ev.append((11500, "knob2 0.5"))
log = run(P, ev)
x = audio(P).mean(1)
check("audio looper plays back", rms(x, 2.6, 3.0) > 0.02, f"rms {rms(x, 2.6, 3.0):.3f}")
g3 = [f0(x[int(t * SR):int((t + 0.1) * SR)], lo=150, hi=600) for t in np.arange(6.2, 8.9, 0.1)]
has_g3 = any(abs(cents(fr, 196.0)) < 70 for fr in g3)
check("audio overdub keeps its speed (2x dub plays an octave down at 1x)", has_g3)
after = [f0(x[int(t * SR):int((t + 0.1) * SR)], lo=150, hi=600) for t in np.arange(9.2, 11.2, 0.1)]
check("audio looper undo", not any(abs(cents(fr, 196.0)) < 70 for fr in after) and rms(x, 9.2, 11.2) > 0.01)

# 7. tuning library sends a tuning while the loop keeps playing
ev = [(500, "aux 1"), (550, "aux 0")]
note(ev, 600, 2, 60, 1700)
ev += [(2500, "aux 1"), (2550, "aux 0"), (3000, "notesRaw 61 100"), (3050, "notesRaw 61 0"),
       (3200, "knob1 0.05"), (3400, "aux 1"), (3450, "aux 0"), (8000, "knob2 0.5")]
log = run(P, ev)
x = audio(P).mean(1)
sent = [l for l in log.splitlines() if l.startswith("dmx-sent")]
check("tuning sent while looping", len(sent) >= 96 and rms(x, 3.5, 4.2) > 0.02, f"{len(sent)} MIDI events")

# 8. no clicks while overdubbing the audio looper or afterwards (bursts above 8 kHz; Halo, delay/reverb off)
def hf_clicks(x, a, b, db=18.0):
    seg = x[int(a * SR):int(b * SR)]
    S = np.fft.rfft(seg); f = np.fft.rfftfreq(len(seg), 1 / SR); S[f < 8000] = 0
    hp = np.fft.irfft(S, len(seg)); w = 220
    e = np.array([np.sum(hp[i:i + w] ** 2) for i in range(0, len(hp) - w, w)]) + 1e-12
    return [round(a + i * w / SR, 3) for i in range(2, len(e))
            if 10 * np.log10(e[i] / np.median(e[max(0, i - 40):i + 40])) > db and e[i] > 1e-7]
ev = []
key(ev, 200, 64)
ev += [(300, "knob3 0.5"), (310, "knob3 0"), (320, "knob4 0.5"), (330, "knob4 0")]
key(ev, 400, 60)
ev += [(430, "notesRaw 69 100"), (440, "notesRaw 69 0"), (450, "knob1 0.99"), (460, f"knob1 {HALO}"),
       (470, "notesRaw 60 100"), (480, "notesRaw 60 0")]
key(ev, 1500, 81)
note(ev, 1520, 2, 57, 2100, 90)
key(ev, 3600, 81)
key(ev, 4000, 81)
note(ev, 4050, 3, 64, 6500, 90)
key(ev, 10800, 81)
ev.append((15000, "knob2 0.5"))
run(P, ev)
x = audio(P).mean(1)
cl = hf_clicks(x, 3.7, 14.9)
check("no clicks in audio overdubs or at the loop seam", not cl, f"clicks at {cl[:5]}" if cl else "")

# 9. clearing the audio loop (hold high A) leaves silence, Pre and Post (no stuck block repeating)
from t_aclear import aclear_test
for post in (False, True):
    play, after, _ = aclear_test(P, post)
    check(f"audio loop clear is silent ({'Post' if post else 'Pre'})", play > 0.02 and after < 0.001,
          f"playing {play:.3f} after clear {after:.4f}")

# 9b. audio loop decay: off at the left; at the right the loop fades smoothly to silence within a few passes
from t_adecay import adecay_test
lv0, _ = adecay_test(P, 0.0)
lv1, _ = adecay_test(P, 1.0)
steps = [b / a for a, b in zip(lv1[2:16], lv1[3:17]) if a > 0.004]
p0, p5 = np.mean(lv0[0:4]), np.mean(lv0[20:24])        # whole 1 s passes, 5 s apart
check("audio loop decay off keeps the level", abs(p5 / p0 - 1) < 0.05, f"{p0:.3f} -> {p5:.3f}")
check("audio loop decay fades smoothly to silence", lv1[-1] < 0.001 and min(steps) > 0.4,
      f"end {lv1[-1]:.4f}, steepest 0.25 s step x{min(steps):.2f}")

from t_adubdecay import adubdecay_test
e_ = adubdecay_test(P)
check("audio loop decay continues while overdubbing", all(0.3 < b / a < 0.5 for a, b in zip(e_, e_[1:])),
      " ".join(f"{b / a:.2f}" for a, b in zip(e_, e_[1:])))
from t_areuse import areuse_test
old_, new_ = areuse_test(P)
check("an overdub after a clear never plays the old loop", old_ > 0.02 and new_ < 0.001, f"{new_:.4f}")

# 9c. freeze (high C): taps stack layers that hold after the notes end, the 7th fades the 1st, hold = all off
from t_freeze import freeze_test, band as fband
x, log, th = freeze_test(P, 2)
held = fband(x, 3.4, 4.2, 110.0) > 20 and fband(x, 3.4, 4.2, 164.8) > 20      # A2 and E3 (DM48 plays them an octave down)
check("freeze holds two stacked layers", held and not errors(log),
      f"A {fband(x, 3.4, 4.2, 110.0):.0f} E {fband(x, 3.4, 4.2, 164.8):.0f}")
check("freeze long hold fades everything out", rms(x, th + 3.0, th + 3.5) < 0.001, f"{rms(x, th + 3.0, th + 3.5):.4f}")
x, log, th = freeze_test(P, 7)
check("7th freeze fades out the 1st layer", fband(x, 9.6, 10.4, 110.0) < 5 and fband(x, 9.6, 10.4, 164.8) > 20,
      f"first {fband(x, 9.6, 10.4, 110.0):.0f} second {fband(x, 9.6, 10.4, 164.8):.0f}")

# 10. audio loop pitch is continuous (+3.5 semitones)
from t_apitch import apitch_test
sh_ = apitch_test(P)
check("audio loop pitch is continuous (+3.5 st)", sh_ is not None and abs(sh_ - 3.5) < 0.15, f"{sh_:+.2f} st" if sh_ else "")

from t_apitch import aspeed_test
got_, want_ = aspeed_test(P)
check("audio loop speed is continuous (1.82x, tape pitch)", got_ is not None and abs(got_ - want_) < 0.15,
      f"{got_:+.2f} st, expected {want_:+.2f}" if got_ else "")
got_, want_ = aspeed_test(P, knob=0.44 - 0.44 / 6)       # left of centre: slower (0.5x, an octave down)
check("audio loop speed left of centre slows down (0.5x)", got_ is not None and abs(got_ - want_) < 0.15,
      f"{got_:+.2f} st, expected {want_:+.2f}" if got_ else "")

# 11. glide and legato (VOICE page)
from t_glide import glide_tests
g = glide_tests(P)
mid = lambda tr, i: tr[i] if tr[i] is not None else 0
check("poly glide (A3 -> A4 over 0.5 s)", 61 < mid(g["poly"], 12) < 65 and abs(mid(g["poly"], 40) - 68.9) < 0.3,
      f"at 0.24 s {mid(g['poly'], 12)}")
check("glide legato-only: no glide without overlap", abs(mid(g["gap"], 5) - 68.9) < 0.3)
check("mono legato glides up and back", 61 < mid(g["mono"], 37) < 65 and abs(mid(g["mono"], 60) - 68.9) < 0.3
      and 61 < mid(g["mono"], 87) < 65 and abs(mid(g["mono"], 120) - 56.9) < 0.3,
      f"{mid(g['mono'], 37)} {mid(g['mono'], 60)} {mid(g['mono'], 87)} {mid(g['mono'], 120)}")

# 11b. the arpeggiator: on, it plays the held chord's notes in turn; off again, notes pass straight through
ev = [(300, "notesRaw 78 100"), (350, "notesRaw 78 0")]
for ch, n in ((2, 60), (3, 64), (4, 67)):
    ev += [(500, f"eng-in 0 {ch} {n} 90"), (3000, f"eng-in 0 {ch} {n} 0")]
ev += [(500 + k * 20, f"eng-in 4 2 11 {int(30 + 97 * k / 124)}") for k in range(125)]
ev += [(3300, "notesRaw 78 100"), (3350, "notesRaw 78 0"), (3600, "eng-in 0 2 62 100"), (3601, "eng-in 4 2 11 100"),
       (4600, "eng-in 0 2 62 0"), (5200, "knob3 0.2")]
log = run(P, ev, extra_prints=["eng-live"])
_ons = [l.split()[3] for l in log.splitlines() if l.startswith("eng-live: 0") and not l.endswith(" 0")]
x = audio(P).mean(1)
_f = f0(x[int(3.8 * SR):int(4.4 * SR)])
check("arpeggiator steps through the held chord; off, notes pass", {"60", "64", "67"} <= set(_ons[:-1]) and
      len(_ons) >= 10 and abs(cents(_f, 293.66)) < 40, f"{len(_ons)} note-ons; after off {_f:.0f} Hz")

# 11c. each voice's bit in [array engchmask] is on the channel it last played, and nowhere else (bends, breath and
# timbre go straight to the one voice on their channel: a stale bit would send them to a voice that left it)
_mask = os.path.join(os.path.abspath(P), "h_mask.txt")


def _dump(c):
    c.c(c.obj("r h-dump", 900, 600), 0, c.msg("; engchmask write h_mask.txt", 900, 630), 0)   # (beside main.pd)


ev = [(100, "notesRaw 69 100"), (150, "notesRaw 69 0")]
_plays = [(2, 50), (3, 52), (4, 55), (5, 57), (2, 59), (6, 60), (7, 62), (8, 64), (9, 65), (10, 67), (3, 69)]
for k, (ch, n) in enumerate(_plays):
    ev += [(500 + 120 * k, f"eng-in 0 {ch} {n} 100"), (600 + 120 * k, f"eng-in 0 {ch} {n} 0")]
log = run(P, ev + [(3000, "h-dump bang"), (3200, "knob1 0.1")], extra=_dump)
_vals = [int(float(w)) for w in open(_mask).read().split()]
_bits = sum(bin(v).count("1") for v in _vals)
# (8 voices, round-robin: the last 8 notes' channels)
_want = sorted({ch for ch, _ in _plays[-8:]})
check("each voice is on one channel in the routing masks", _bits == 8 and sorted(ch for ch, v in enumerate(_vals) if v) == _want,
      f"{_bits} bits on channels {[ch for ch, v in enumerate(_vals) if v]}")

# 11d. an effect switched off at mix 0 doesn't keep its tail: turned up again over silence, it is silent
# (a switched-off delay line keeps what it held: the reverb played its old tail -12 dB, the delay its old echoes)
for _k, _fx in ((4, "reverb"), (3, "delay")):
    _o = 3 if _k == 4 else 4
    ev = [(100, "notesRaw 64 100"), (150, "notesRaw 64 0"), (200, f"knob{_k} 0"), (220, f"knob{_k} 0.6"), (250, "eng-dfb 0.85"),
          (300, "eng-rsize 0.9"), (400, "notesRaw 60 100"), (450, "notesRaw 60 0"), (500, "notesRaw 64 100"), (550, "notesRaw 64 0"),
          (600, f"knob{_o} 1"), (620, f"knob{_o} 0"), (1000, "eng-in 0 2 57 100"), (1001, "eng-in 4 2 11 120"),
          (1400, "eng-in 0 2 57 0"), (1600, f"knob{_k} 0"), (5000, f"knob{_k} 0.6"), (6000, "knob1 0.1")]
    log = run(P, ev)
    x = audio(P).mean(1)
    check(f"{_fx} switched off at mix 0 keeps no old tail", rms(x, 1.45, 1.6) > 0.02 and rms(x, 5.05, 5.6) < 0.001,
          f"tail {rms(x, 1.45, 1.6):.4f}, mix up again over silence {rms(x, 5.05, 5.6):.5f}")
# the loop's pitch shifter: its delay lines are written outside its switched part (else, switched on again, its first
# window plays the loop as it was when it was last switched off - another loop, after a clear)
_lines = open(os.path.join(P, "main.pd")).read().split(";\n")
_inps, _bad = False, []
for _l in _lines:
    if _l.startswith("#N canvas") and _l.split()[-2] == "pitch-shift":
        _inps = True
    elif _l.startswith("#X restore") and _l.split()[-1] == "pitch-shift":
        _inps = False
    elif _inps and "delwrite~ \\$0-aps" in _l:
        _bad.append(_l)
_have = any("delwrite~ \\$0-aps" in _l for _l in _lines)
check("the loop pitch shifter's delay lines are written while it is switched off", _have and not _bad,
      "inside the switched part" if _bad else ("found outside" if _have else "not found"))

# 12. CPU: messages reach only the engine that runs; nothing piles up over a long session
# (a switched-off [vline~] queues every message it gets: Glint's strike, sent to every voice's switched-off Glint,
# made each note cost more than the last)
import re as _re
_lines = open(os.path.join(P, "ehost.pd")).read().split(";\n")
_objs = [" ".join(l.split()[4:]) for l in _lines if l.startswith(("#X obj", "#X msg", "#X text"))]
_eng = [i for i, o in enumerate(_objs) if o.startswith("\\$2 eng")]
_into = [_objs[int(l.split()[2])] for l in _lines if l.startswith("#X connect") and int(l.split()[4]) in _eng]
# (its own name, which the voice sends to only while it is the selected engine; the fade spigot, open while it
# fades out; or the replay - never a name every engine of the voice hears)
_ok = ("r \\$1-pitch-\\$3", "r \\$1-level-\\$3", "r \\$1-timbre-\\$3", "spigot", "route 0 1 2")
check("an engine hears its voice only while it runs (its own name, its fade gate, or its replay)",
      len(_eng) == 1 and len(_into) >= 7 and all(o.startswith(_ok) for o in _into), ", ".join(sorted(set(_into))))
# switched to while a bent note sounds: the new engine starts at the bent pitch (the replay)
ev = [(100, "notesRaw 69 100"), (150, "notesRaw 69 0"), (200, f"knob1 {HALO}"),
      (600, "eng-in 0 2 57 100"), (601, "eng-in 4 2 11 100"), (900, f"eng-in 1 2 {8192 + 2048} 0")]
_sw = [e for e in ("volt", "velvet", "lyra") if e in ENGINES]
for k, e in enumerate(_sw):
    ev.append((1500 + 1000 * k, f"knob1 {(ENGINES.index(e) + 0.5) / NE}"))
ev += [(1500 + 1000 * len(_sw), "eng-in 0 2 57 0"), (2000 + 1000 * len(_sw), "knob1 0.1")]
log = run(P, ev)
x = audio(P).mean(1)
_ref = f0(x[int(1.0 * SR):int(1.4 * SR)])                  # (the bent pitch, on Halo before the first switch)
_dev = [cents(f0(x[int((1.6 + k) * SR):int((2.4 + k) * SR)]), _ref) for k in range(len(_sw))]
check("an engine switched to under a bent note plays the bent pitch", _ref > 400 and all(abs(d) < 25 for d in _dev),
      f"bent {_ref:.0f} Hz; " + ", ".join(f"{e} {d:+.0f} c" for e, d in zip(_sw, _dev)))
import t_long
_f = t_long.fast(P, 8)
# (each half's quietest minute: this machine's load can add a minute or two of noise; a leak climbs throughout)
_h = len(_f) // 2
_a, _b = min(_f[:_h] or [0]), min(_f[-_h:] or [0])
check("nothing piles up: 50 notes a second for 8 minutes (audio off)", len(_f) >= 6 and _b < _a * 1.5,
      f"CPU per minute {' '.join(f'{v:.0f}' for v in _f)} ms")
_r, _e = t_long.measure(P, 26)
_a, _b, _s = t_long.trend(_r)
check("nothing piles up over a 26-minute session (everything playing)", len(_r) >= 20 and _b < _a * 1.25 and not _e,
      f"first third {_a / 600:.2f} %, last third {_b / 600:.2f} % of one core here, trend {_s:+.1f} % per 10 min")

# 12b. a long MPE MIDI loop (take + overdub, bends and breath every 5 ms on 4 channels each: ~9 000 events) costs
# what its events cost: no step that grows with the loop's length. [text get]/[text insert]/[text delete] count lines
# from the top, so playing (two gets an event), a speed change or undo (a get or delete for every line) and
# recording (an insert an event) grew with the square of its length: 5 s of CPU a minute to play a 12 600-event
# loop on a PC, 0.25-0.35 s for a speed change, 0.67 s for an undo (x10-15 on the Organelle).
def _timed(c):
    for k, (rcv, msg) in enumerate((("h-speed", "eng-loop-speed"), ("h-undo", "eng-loop-undo"))):
        r = c.obj(f"r {rcv}", 900 + 300 * k, 600)
        t = c.obj("t b a b", 900 + 300 * k, 625)
        c.c(r, 0, t, 0)
        rt = c.obj("realtime", 900 + 300 * k, 700)
        c.c(t, 2, rt, 0)
        c.c(t, 1, c.obj(f"s {msg}", 950 + 300 * k, 650), 0)
        c.c(t, 0, rt, 1)
        c.c(rt, 0, c.obj(f"print T-{rcv}", 900 + 300 * k, 730), 0)
    t_long.cpuclock(c)


def _layer(t0, chans, dur=2900):
    e = []
    for v in chans:
        e += [(t0 + 100 + v, f"eng-in 0 {v} {50 + 4 * v} 100"), (t0 + dur + v, f"eng-in 0 {v} {50 + 4 * v} 0")]
    for t in range(t0 + 110, t0 + dur, 5):
        for v in chans:
            e += [(t, f"eng-in 1 {v} {8192 + int(800 * np.sin(t / 90 + v))} 0"),
                  (t, f"eng-in 4 {v} 11 {60 + int(50 * np.sin(t / 130 + v))}")]
    return e


ev = [(100, "notesRaw 69 100"), (150, "notesRaw 69 0"), (200, f"knob1 {HALO}"), (1000, "aux 1"), (1050, "aux 0")]
ev += _layer(1000, (2, 3, 4, 5)) + [(4000, "aux 1"), (4050, "aux 0"), (4100, "aux 1"), (4150, "aux 0")]
ev += _layer(4100, (6, 7, 8, 9)) + [(7400, "aux 1"), (7450, "aux 0")]
ev += [(60000, "h-speed 0.9"), (61000, "h-speed -1"), (122000, "h-speed 1"), (123000, "h-undo bang"), (125000, "knob3 0.2")]
log = run(P, ev, record=False, dsp=False, timeout=900, extra=_timed)
_t = {}
for l in log.splitlines():
    if l.startswith("T-"):
        _t.setdefault(l.split(":")[0][2:], []).append(float(l.split()[-1]))
_rt = [float(l.split()[-1]) for l in log.splitlines() if l.startswith("RT:")][1:]   # (minute 1: forward, 2: reverse)
check("a long MIDI loop: speed changes, undo and playback don't grow with its length",
      _t.get("h-speed") and max(_t["h-speed"]) < 40 and _t.get("h-undo") and max(_t["h-undo"]) < 40 and len(_rt) >= 2
      and _rt[0] < 1500 and _rt[1] < 1500,
      f"speed change {max(_t.get('h-speed', [0])):.1f} ms, undo {max(_t.get('h-undo', [0])):.1f} ms, CPU a minute "
      f"playing forward {_rt[0] if _rt else '?'} ms, reverse {_rt[1] if len(_rt) > 1 else '?'} ms")

# 13. Pd 0.53 (the Organelle's) and vanilla core only - offline Pd is usually newer, so these are checked by hand
import glob as _glob
_files = _glob.glob(os.path.join(P, "*.pd")) + _glob.glob(os.path.join(P, "engines", "*.pd")) + \
    _glob.glob(os.path.join(P, "engines", "lib", "*.pd"))
_EXTRA = ("sigmund~", "bonk~", "fiddle~", "bob~", "choice", "loop~", "lrshift~", "pique", "pd~", "stdout")
_KNOWN = {"abs", "cos", "sin", "tan", "sqrt", "fmod", "if", "int", "max", "min", "pow", "random", "exp", "log",
          "atan", "atan2", "floor", "ceil", "rint", "log10"}
_found, _sigcut, _used, _vline = set(), [], set(), []
for _f in _files:
    _stack = [[]]
    _rel = os.path.relpath(_f, P)
    for _ln in open(_f).read().split(";\n"):
        _ln = _ln.strip()
        _w = _ln.split()
        if _ln.startswith("#N canvas"):
            _stack.append([])
        elif _ln.startswith("#X restore"):
            _stack.pop()
            _stack[-1].append("subpatch")
        elif _ln.startswith(("#X obj", "#X msg", "#X text", "#X floatatom", "#X symbolatom", "#X array")):
            _stack[-1].append(" ".join(_w[4:]) if _w[1] == "obj" else _w[1])
            if _w[1] == "obj" and len(_w) > 4:
                if _w[4] in _EXTRA:
                    _found.add(_w[4])
                if _w[4] in ("expr", "expr~", "fexpr~"):
                    _used |= set(_re.findall(r"([A-Za-z_][A-Za-z_0-9]*)\s*\(", " ".join(_w[5:])))
                if _w[4] == "vline~" and not _rel.startswith("engines"):
                    _vline.append(_rel)
        elif _ln.startswith("#X connect"):
            _a, _, _b, _bi = map(int, _w[2:6])
            _o = _stack[-1]
            if _bi >= 1 and _o[_b].split()[:1] in (["lop~"], ["hip~"], ["bp~"]) and _o[_a].split()[0].endswith("~"):
                _sigcut.append(f"{_rel}: {_o[_a]} -> {_o[_b]}")
check("only Pd's core objects (nothing from extra)", not _found, ", ".join(sorted(_found)) or "none")
# a signal into lop~ / hip~ / bp~'s cutoff is Pd 0.54's: in 0.53 the connection fails without a word and the filter
# sits closed (build a one-pole from rpole~ instead: k = 2 pi f / sr, at most 1)
check("no signal cutoffs into lop~ / hip~ / bp~ (the Organelle's Pd)", not _sigcut, "; ".join(_sigcut[:3]) or "none")
# expr's newer functions (mtof, ftom, dbtorms ...) may not be in 0.53's: write them out as arithmetic
check("expr: only long-standing functions (the Organelle's Pd)", _used <= _KNOWN,
      ", ".join(sorted(_used - _KNOWN)) or "none new")
# a [vline~] outside an engine would get no input gate (ehost): a switched-off one queues every message it gets
check("vline~ only inside engines (behind ehost's gate)", not _vline, ", ".join(sorted(set(_vline))) or "none")

# 14. the screen: nothing sent while nothing changes; frames at most every 60 ms (120 while the CPU is above 70 %)
# (the OLED's messages go out over OSC from the same Pd, and its program runs on the same core)
def _flips(c):
    """counts oscOut messages (printed on h-count) and prints the time between flips; h-busy N fakes the CPU meter"""
    r = c.obj("r oscOut", 900, 700)
    tb = c.obj("t b", 900, 720)
    n, inc = c.obj("f 0", 900, 740), c.obj("+ 1", 950, 740)
    c.c(r, 0, tb, 0)
    c.c(tb, 0, n, 0)
    c.c(n, 0, inc, 0)
    c.c(inc, 0, n, 1)
    cnt = c.obj("f", 1000, 760)
    c.c(inc, 0, cnt, 1)
    c.c(c.obj("r h-count", 1000, 700), 0, cnt, 0)
    c.c(cnt, 0, c.obj("print NMSG", 1000, 790), 0)
    rf = c.obj("route /oled/gFlip", 1100, 720)
    c.c(r, 0, rf, 0)
    tf = c.obj("t b b", 1100, 745)
    c.c(rf, 0, tf, 0)
    tm = c.obj("timer", 1100, 770)
    c.c(tf, 1, tm, 1)                  # the time since the last flip ...
    c.c(tf, 0, tm, 0)                  # ... then restart
    c.c(tm, 0, c.obj("print FLIPDT", 1100, 800), 0)
    c.c(c.obj("r h-busy", 1200, 700), 0, c.obj("v engcpu", 1200, 730), 0)


def _screen(ev, secs):
    """-> OLED messages a second from 5 s on (after start-up), and the times between flips"""
    log = run(P, ev + [(5000, "h-count bang"), (secs * 1000, "h-count bang"), (secs * 1000 + 100, "knob3 0.2")],
              extra=_flips, record=False, dsp=False)
    n = [float(l.split()[-1]) for l in log.splitlines() if l.startswith("NMSG:")]
    dts = [float(l.split()[-1]) for l in log.splitlines() if l.startswith("FLIPDT:")][1:]
    return (n[-1] - n[0]) / (secs - 5) if len(n) == 2 else 999, dts


_idle, _ = _screen([], 20)
_br = [(1000, "eng-in 0 2 60 100")] + [(t, f"eng-in 4 2 11 {70 + int(40 * np.sin(t / 300))}") for t in range(1100, 10000, 10)]
_play, _dt = _screen(_br, 10)
_busy, _dtb = _screen(_br + [(t, "h-busy 85") for t in range(500, 10000, 20)], 10)
_med = lambda v: sorted(v)[len(v) // 2] if v else 0
# a knob turned: its row is drawn at most once a frame, with its latest value (it was drawn at every move)
_kn, _ = _screen([(500, "notesRaw 60 100"), (550, "notesRaw 60 0")] + [(5000 + 20 * k, f"knob1 {0.3 + 0.004 * k:.3f}")
                                                                          for k in range(250)], 10)
check("screen: a knob turned 50 moves a second is drawn at most once a frame", _kn < 150,
      f"{_kn:.0f} OLED messages a second (every move drawn: ~260)")
check("screen: nothing sent while idle, frames 60 ms apart, 120 when the CPU is above 70 %",
      _idle < 8 and _dt and min(_dt) >= 59 and _dtb and _med(_dtb) >= 119,
      f"idle {_idle:.1f} messages/s; breathing {_play:.0f}/s, flips >= {min(_dt or [0]):.0f} ms apart; "
      f"busy: median {_med(_dtb):.0f} ms")

print()
if failures:
    print(f"{len(failures)} check(s) failed: {', '.join(failures)}")
    sys.exit(1)
print("All checks passed.")
