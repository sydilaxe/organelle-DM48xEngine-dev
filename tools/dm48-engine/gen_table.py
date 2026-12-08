"""Table: a wavetable synth. Twenty-one tables of eight frames each: Classic, PWM, Harmonic, Vocal, Sync, FM and Fold made here; eight banks of
Wiard-designed ROMs (waves/roms: morph.256 and bosch.256, the Blacet Miniwave's; 256 points, 8 bits, held as
its DAC steps them); and Saws,
Warm, Hollow, Metallic, Gritty and Bass from single-cycle waves (waves/: eight per table, picked from a 1006-wave
pack spanning dark to bright, near-duplicates dropped);
Position picks the frame (morphing smoothly between neighbours), and breath sweeps the position up by Range. A square
sub-oscillator an octave down (level: the host's Body) goes in with it, then an SSM-style 4-pole low-pass (24 dB/oct,
one resonant peak, a tanh drive at its input after Audity-78's SSM2040 model, MIT) that breath opens and drives.

The tables are made here (make_tables) and saved as engines/wavetables.wav; the host loads it once into [array
engwt0..20] (gen_main). Each frame is stored at six band-limited levels (128, 64, 32 ... 4 harmonics); a voice reads the
level whose top harmonic stays under ~18 kHz at its pitch. Native signal objects only: two [tabread4~] per voice
(frame k and k+1, mixed by the fraction)."""
import os, wave
import numpy as np
from gen_engines import frame, mul, add, chain, ex, finish, r, Ctl, pk, pctl
from gen_wave import sub_square

N, STRIDE, FRAMES, LEVELS = 1024, 1027, 8, 6           # samples per cycle; + 3 guard points (tabread4~)
TABLES = ("classic", "pwm", "harmonic", "vocal", "sync", "fm", "fold",            # made here
          "wm4", "wm5", "wm7", "wm9", "wm14", "wm15", "wb4", "wb14",            # Wiard ROM banks (ROMS)
          "saws", "warm", "hollow", "metallic", "gritty", "bass")                 # waves/<name>/0..7_*.wav
WAVES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "waves")
SIZE = LEVELS * FRAMES * STRIDE                           # per table: one array each, engwt0 .. engwt20
HI = 8192


def _t():
    return np.arange(HI) / HI


def _saw(t):
    return 1 - 2 * t


def _pulse(t, w):
    return np.where(t < w, 1.0, -1.0)


def _tri(t):
    return 1 - 4 * np.abs(t - 0.5) if False else 2 * np.abs(2 * ((t + 0.25) % 1) - 1) - 1


def _spec(amps):
    """sum of sines (harmonic n at amps[n-1])"""
    t = _t()
    return sum(a * np.sin(2 * np.pi * (n + 1) * t) for n, a in enumerate(amps) if a)


def _frames(name):
    t = _t()
    if name == "classic":
        s, tr, sq = np.sin(2 * np.pi * t), _tri(t), _pulse(t, 0.5)
        return [s, tr, 0.5 * tr + 0.5 * _saw(t), _saw(t), 0.5 * _saw(t) + 0.5 * sq, sq, _pulse(t, 0.25),
                _pulse(t, 0.12)]
    if name == "pwm":
        return [_pulse(t, w) for w in (0.5, 0.4, 0.32, 0.25, 0.18, 0.12, 0.07, 0.04)]
    if name == "harmonic":                               # harmonics 1..n, gently falling
        return [_spec([(k + 1) ** -0.8 if k < n else 0 for k in range(n)]) for n in (1, 2, 3, 5, 8, 13, 21, 34)]
    if name == "vocal":                                  # vowel formants (F1-F3) on a 110 Hz voice: u o aw a ae e i y
        vow = ((300, 870, 2240), (450, 800, 2830), (570, 840, 2410), (730, 1090, 2440), (660, 1720, 2410),
               (530, 1840, 2480), (270, 2290, 3010), (250, 1750, 2160))
        out = []
        for fs in vow:
            amps = []
            for k in range(1, 129):
                h = k * 110.0
                a = sum(g * np.exp(-((h - F) / bw) ** 2) for F, bw, g in zip(fs, (90, 120, 160), (1, 0.6, 0.35)))
                amps.append((a + 0.02) / np.sqrt(k))
            out.append(_spec(amps))
        return out
    if name == "sync":                                   # a saw hard-synced to the note, the slave rising
        return [_saw((r * t) % 1) for r in (1, 1.5, 2, 2.5, 3, 4, 5.5, 7)]
    if name == "fm":                                     # 1:1 FM, index rising
        return [np.sin(2 * np.pi * t + i * np.sin(2 * np.pi * t)) for i in (0, 0.5, 1, 1.5, 2.2, 3, 4, 5.5)]
    if name == "fold":                                   # a sine folded harder and harder
        return [np.sin(g * np.pi / 2 * np.sin(2 * np.pi * t)) for g in (1, 1.5, 2, 2.7, 3.5, 4.5, 6, 8)]
    w = _rom(name)
    if w is not None:
        return w
    return [_cycle(f) for f in sorted(os.listdir(os.path.join(WAVES, name)))
            for f in [os.path.join(WAVES, name, f)]]


WSTEPS = (0, 2, 4, 6, 9, 11, 13, 15)                    # 8 of a ROM bank's 16 waves
# Wiard-designed ROMs (Blacet Miniwave / Waveform City format: 16 banks x 16 waves x 256 bytes, 8-bit unsigned), from
# github.com/stretta/miniwave-roms: (table, rom file, bank, reversed so that breath brightens it)
ROMS = {"wm4": ("morph", 4, False), "wm5": ("morph", 5, False), "wm7": ("morph", 7, True), "wm9": ("morph", 9, True),
        "wm14": ("morph", 14, True), "wm15": ("morph", 15, True), "wb4": ("bosch", 4, False),
        "wb14": ("bosch", 14, False)}


def _rom(name):
    """a ROM bank's waves (8 of 16), each 256 points held (as the module's DAC steps them) up to HI points; None if
    name is not a ROM table"""
    if name not in ROMS:
        return None
    rom, bank, rev = ROMS[name]
    d = np.fromfile(os.path.join(WAVES, "roms", rom + ".256"), np.uint8).reshape(16, 16, 256)[bank]
    waves = [(d[i].astype(float) - 128) / 128 for i in WSTEPS]
    return [np.repeat(w, HI // 256) for w in (waves[::-1] if rev else waves)]


def _cycle(path):
    """a single-cycle wave file -> one period at HI samples, its fundamental turned to sine phase (so neighbouring
    frames morph without cancelling)"""
    with wave.open(path) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), "<i2") / 32768.0
    X = np.fft.rfft(x - x.mean())
    k = np.arange(len(X))
    X = X * np.exp(-1j * k * (np.angle(X[1]) + np.pi / 2))
    Y = np.zeros(HI // 2 + 1, complex)
    n = min(len(X), 257)
    Y[:n] = X[:n]
    return np.fft.irfft(Y, HI)


def make_tables():
    """-> (tables, SIZE) floats: per table, level then frame, STRIDE points each: [x[N-1], x[0..N-1], x[0], x[1]]"""
    out = np.zeros((len(TABLES), SIZE))
    for ti, nm in enumerate(TABLES):
        for fi, x in enumerate(_frames(nm)):
            X = np.fft.rfft(x)
            X[0] = 0
            gain = None
            for lv in range(LEVELS):
                h = 128 >> lv
                Y = np.zeros(N // 2 + 1, complex)
                Y[1:h + 1] = X[1:h + 1]
                y = np.fft.irfft(Y, N) * (N / HI)
                if gain is None:                         # level matched (RMS 0.35), never above 0.98 peak
                    gain = min(0.35 / max(1e-9, np.sqrt(np.mean(y ** 2))), 0.98 / np.max(np.abs(y)))
                y = y * gain
                o = (lv * FRAMES + fi) * STRIDE
                out[ti, o:o + STRIDE] = np.concatenate(([y[-1]], y, y[:2]))
    return np.clip(out, -0.999, 0.999)


def save_tables(path):
    """one channel per table (the host reads channel k into [array engwtk])"""
    d = (make_tables().T * 32767).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(len(TABLES))
        w.setsampwidth(2)
        w.setframerate(44100)
        w.writeframes(d.tobytes())


def table(path):
    save_tables(os.path.join(os.path.dirname(path), "wavetables.wav"))
    e, pl, env, tb = frame("Table - a wavetable synth. Knobs: Table (classic, pwm, harmonic, vocal, sync, fm, "
                           "fold, wm4, wm5, wm7, wm9, wm14, wm15, wb4, wb14, saws, warm, hollow, metallic, gritty, bass), Position (the frame), Range (how far breath sweeps the position), Cutoff. Body: "
                           "a square sub an octave down. Breath: louder, sweeps the table, opens the filter. Reads "
                           "[array engwt0..20] (engines/wavetables.wav, loaded by the host).")
    p2, p3, p4, bamt = (r(e, n, 650 + i * 90, 30) for i, n in enumerate(("$1-p2~", "$1-p3~", "$1-p4~", "eng-bamt~")))
    eb = mul(e, env, bamt, 650, 80)                      # breath x Breath>Tone
    c = Ctl(e, 300, 100)
    ebi = c.i(eb)
    fi = c.freq(pl, c.pmod(env))
    f = c.f(fi)
    nn = c.f(c.ex("$v1 / max(1, $v2)", [c.i(r(e, "eng-sawk", 150, 180)), fi]))
    # position 0..7 (frames): Position + breath x Range, the top frame reached at 1
    pos = c.ex("min(6.999, 7 * min(1, $v1 + $v2 * $v3))", [c.i(p2), ebi, c.i(p3)])
    k = c.ex("$v1 - fmod($v1, 1)", [pos])
    frac = c.f(c.ex("$v1 - $v2", [pos, k]))
    lv = c.ex("($v1 > 140) + ($v1 > 280) + ($v1 > 560) + ($v1 > 1120) + ($v1 > 2240)", [fi])
    # the index: phase x N + 1 + the frame's start (under 50000: float precision ~0.004 sample)
    onset = c.f(c.ex(f"($v1 * {FRAMES} + $v2) * {STRIDE} + 1", [lv, k]))
    idx = add(e, chain(e, f, ["phasor~", f"*~ {N}"], 20, 280), onset, 20, 330)
    a, b = e.obj("tabread4~ engwt0", 20, 360), e.obj("tabread4~ engwt0", 200, 360)
    e.c(idx, 0, a, 0)
    e.c(chain(e, idx, [f"+~ {STRIDE}"], 200, 335), 0, b, 0)
    # Table picks the array (a message, only when the knob crosses into another table)
    st = chain(e, e.obj("r $1-p1", 450, 220), [f"expr min({len(TABLES) - 1}, int($f1 * {len(TABLES)}))", "change -1"],
               450, 245)
    sm = e.msg("set engwt$1", 450, 300)
    e.c(st, 0, sm, 0)
    e.c(sm, 0, a, 0)
    e.c(sm, 0, b, 0)
    d = e.obj("-~", 200, 390)
    e.c(b, 0, d, 0)
    e.c(a, 0, d, 1)
    osc = add(e, a, mul(e, d, frac, 200, 415), 20, 440)
    sub = mul(e, sub_square(e, f, nn, 450, 300), r(e, "eng-body~", 650, 440), 450, 460)
    src = add(e, osc, sub, 20, 480)
    # SSM-style 4-pole low-pass; Cutoff 60 Hz .. 6 kHz, breath up to 4
    # octaves more, MPE timbre +-1 (kept under 6 kHz: vcf~ stays stable)
    cut = c.o(c.ex("min(6000, 60 * pow(2, $v1 * 6.6 + $v2 * 4 + ($v3 - 0.5) * 2))", [c.i(p4), ebi, c.i(tb)]))
    # tanh drive at the input, as Audity-78's SSM2040 model (fastTanh: x (27 + x^2) / (27 + 9 x^2), |x| <= 3);
    # breath drives it harder (1 .. 3), its level compensated as there
    p6i = c.i(pk(e, 6))                                  # Drive: breath's drive (2) and its compensation
    drive = c.o(c.ex("1 + $v1 * $v2 * 4", [ebi, p6i]))
    comp = c.o(c.ex("1 / (1 + $v1 * $v2)", [ebi, p6i]))
    x = chain(e, mul(e, src, drive, 20, 500), ["clip~ -3 3"], 20, 520)
    x2 = mul(e, x, x, 150, 520)
    num = mul(e, x, chain(e, x2, ["+~ 27"], 150, 545), 20, 570)
    den = chain(e, x2, ["*~ 9", "+~ 27"], 250, 545)
    sat = e.obj("/~", 20, 600)
    e.c(num, 0, sat, 0)
    e.c(den, 0, sat, 1)
    # two one-pole stages ([slop~] kept linear: a plain low-pass with a signal cutoff) and a resonant 2-pole
    v1, v2 = e.obj("slop~ 0 1e+09 0 1e+09 0", 20, 630), e.obj("slop~ 0 1e+09 0 1e+09 0", 20, 655)
    v3 = e.obj("vcf~ 2.2", 20, 680)
    e.c(pctl(e, 5, "2.2 * pow(2, $f1 * 2 - 1)"), 0, v3, 2)                 # Reso: Q 1.1 .. 4.4
    e.c(mul(e, sat, comp, 20, 615), 0, v1, 0)
    e.c(v1, 0, v2, 0)
    e.c(v2, 0, v3, 0)
    for v in (v1, v2, v3):
        e.c(cut, 0, v, 1)
    lp = e.obj("*~ 1", 20, 710)
    e.c(v3, 1, lp, 0)
    finish(e, lp, env, 1.35, 20, 740, path)


ENGINES = {"table": (table, "Table Position Range Cutoff", "0 0.3 0.5 0.5")}
