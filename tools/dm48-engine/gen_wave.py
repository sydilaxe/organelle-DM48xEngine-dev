"""Wave: the plain synth waveforms - pulse, triangle, saw, sine - through a simple low-pass.

Breath (the host's level, scaled by Breath>Tone where it shapes the tone) moves the level, opens the filter and moves
the pulse width; on the sine it brings in harmonics 2..6, each softer than the one before (n-th at g^(n-1) / n, g
rising with breath): a pure sine when soft, a flute, then a reed when blown hard. Each waveform is its own switched
subpatch (gen_hybrid.modes): only the one chosen runs. Native signal objects only."""
from gen_engines import frame, mul, add, chain, ex, finish, r, Ctl, pk, pctl
from gen_hybrid import modes

SHAPES = ("pulse", "triangle", "saw", "sine")


def _saw_from(s, ph, n, x, y):
    """a band-limited saw (-0.5 .. 0.5) from a phase 0..1 and n = sr / (2.5 f), as lib/bsaw computes it"""
    u = chain(s, ph, ["+~ 0.5", "wrap~", "-~ 0.5"], x, y)
    w = chain(s, mul(s, u, n, x + 120, y + 75), ["clip~ -0.5 0.5", "*~ 0.5", "-~ 0.25", "cos~", "*~ 0.5"],
              x + 120, y + 100)
    out = s.obj("-~", x, y + 240)
    s.c(u, 0, out, 0)
    s.c(w, 0, out, 1)
    return out


def sub_square(s, f, n, x, y):
    """a band-limited square one octave below f: saw(ph) - saw(ph + 1/2) at f / 2 (n: sr / (2.5 f))"""
    ph = chain(s, f, ["*~ 0.5", "phasor~"], x, y)
    n2 = chain(s, n, ["*~ 2"], x + 150, y)
    a = _saw_from(s, ph, n2, x, y + 40)
    b = _saw_from(s, chain(s, ph, ["+~ 0.5"], x + 300, y + 20), n2, x + 300, y + 40)
    d = s.obj("-~", x, y + 300)
    s.c(a, 0, d, 0)
    s.c(b, 0, d, 1)
    return d


def m_pulse(s, ins):
    """saw(phase) - saw(phase - width): a pulse of that width (w - 1 for a fraction w of the cycle, w the rest: no DC),
    both edges band-limited"""
    f, n, wid, _ = ins
    ph = chain(s, f, ["phasor~"], 20, 60)
    ph2 = ex(s, "$v1 - $v2 + 1", [ph, wid], 300, 60)
    a, b = _saw_from(s, ph, n, 20, 100), _saw_from(s, ph2, n, 300, 100)
    d = s.obj("-~", 20, 400)
    s.c(a, 0, d, 0)
    s.c(b, 0, d, 1)
    return chain(s, d, ["*~ 1.6"], 20, 430)


def m_triangle(s, ins):
    """4 |u| - 1 from the phase (its harmonics fall as 1/n^2: little aliasing)"""
    f = ins[0]
    u = chain(s, f, ["phasor~", "-~ 0.5", "abs~"], 20, 60)
    return chain(s, u, ["*~ 4", "-~ 1"], 20, 140)


def m_saw(s, ins):
    f, n = ins[0], ins[1]
    b = s.obj("lib/bsaw", 20, 60)
    s.c(f, 0, b, 0)
    s.c(n, 0, b, 1)
    return chain(s, b, ["*~ 1.6"], 20, 100)


def m_sine(s, ins):
    """the sine, and harmonics 2..6 that breath brings in: n-th at g^(n-1) / n (none above 16 kHz)"""
    f, _, _, g = ins
    total = chain(s, f, ["osc~"], 20, 60)
    for k in range(2, 7):
        x = 20 + (k - 1) * 130
        o = chain(s, f, [f"*~ {k}", "osc~"], x, 90)
        a = ex(s, f"pow($v1, {k - 1}) * {1 / k:.5f} * ($v2 * {k} < 16000)", [g, f], x, 150)
        total = add(s, total, mul(s, o, a, x, 200), x, 240)
    return total


def wave(path):
    e, pl, env, tb = frame("Wave - the plain synth waveforms through a simple low-pass. Knobs: Shape (pulse, "
                           "triangle, saw, sine), Cutoff, Width (the pulse's width; on the sine, how far breath "
                           "brings in harmonics), Reso. Breath: louder, the filter opens, the pulse width moves, the "
                           "sine gains harmonics.")
    p2, p3, bamt = (r(e, n, 650 + i * 90, 30) for i, n in enumerate(("$1-p2~", "$1-p3~", "eng-bamt~")))
    eb = mul(e, env, bamt, 650, 80)                        # breath x Breath>Tone
    c = Ctl(e, 300, 100)                                   # pitch, rates, width, harmonics and cutoff at sr/8
    ebi, p3i = c.i(eb), c.i(p3)
    fi = c.freq(pl, c.pmod(env))
    f = c.f(fi)
    nn = c.f(c.ex("$v1 / max(1, $v2)", [c.i(r(e, "eng-sawk", 150, 180)), fi]))   # sr / (2.5 f)
    # pulse width: Width 5..50 %, breath moves it up to 40 % of the way to the other side
    wid = c.o(c.ex("min(0.95, max(0.05, 0.05 + $v1 * 0.45 + $v2 * $v3 * 0.8 * (0.95 - 0.05 - $v1 * 0.45)))",
                   [p3i, ebi, c.i(pk(e, 6))]))                               # BrWidth (0.4)
    # sine harmonics: g rises with breath, up to Width's ceiling (a little even at Width 0)
    g = c.o(c.ex("min(0.95, $v1 * (0.25 + $v2 * 0.75))", [ebi, p3i]))
    osc = modes(e, "$1-p1", SHAPES, (m_pulse, m_triangle, m_saw, m_sine), [f, nn, wid, g], 20, 300,
                gains=(0.89, 1.17, 1.36, 1.0))
    # low-pass: Cutoff 80 Hz .. 6 kHz; breath opens it up to 4 octaves, MPE timbre +-1 (kept under 6 kHz, Q 1 .. 4.5: vcf~ goes silent when cutoff / Q passes ~7 kHz)
    cut = c.o(c.ex("min(6000, 80 * pow(2, $v1 * 6.2 + $v2 * $v4 * 8 + ($v3 - 0.5) * 2))",
                   [c.i(p2), ebi, c.i(tb), c.i(pk(e, 5))]))                  # BrOpen (4 octaves)
    # the sub-oscillator: a square an octave down, its level the host's Body, into the filter with the wave
    sub = mul(e, sub_square(e, f, nn, 700, 300), r(e, "eng-body~", 900, 440), 700, 460)
    vcf = e.obj("vcf~ 0.8", 20, 520)
    e.c(add(e, osc, sub, 20, 490), 0, vcf, 0)
    e.c(cut, 0, vcf, 1)
    e.c(chain(e, e.obj("r $1-p4", 400, 455), ["expr 1 + $f1 * 3.5"], 400, 480), 0, vcf, 2)   # (q: a number)
    finish(e, chain(e, vcf, ["*~ 1"], 20, 600, outlet=1), env, 0.73, 20, 640, path)   # (vcf~'s right outlet: the low-pass)


ENGINES = {"wave": (wave, "Shape Cutoff Width Reso", "0.125 0.5 0.5 0.2")}
