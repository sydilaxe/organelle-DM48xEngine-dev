"""The OLED: every drawing message goes through one relay ([s eng-oled]) that marks the screen to be shown; frames
every 60 ms (120 while the CPU is above 70 %) redraw only the parts of the status strip that changed and flip only
when something was drawn. The status strip (top 8 pixel rows, above the 5 text lines):
   [10 page tabs]  [loop bar: progress / blinking while recording]  [arp dot]  [breath meter]
Also the page rows, the scope / loop views and the CPU meter."""
from pdgen import Canvas
from sec_ui import PAGES
from sec_core import chain, to, msg_to, setv

OSC = "s eng-oled"          # every drawing message: through the relay in oled() (it marks the screen to be shown)
TICK, TICK_BUSY, BUSY = 60, 120, 70     # ms between frames; while the CPU is above BUSY %


def region(o, fr, outlet, sig, clear, x, y):
    """one part of the strip: redrawn only when its state [expr sig] changed (or after a full redraw).
    -> the trigger whose outlets draw it (after the clear)"""
    ch = chain(o, fr, [f"expr {sig}", "change -1"], x, y, outlet=outlet)
    o.c(msg_to(o, o.obj("r $0-stripall", x + 120, y), "set -1", x + 120, y + 25), 0, ch, 0)
    t = to(o, ch, "t b b", x, y + 50)
    o.c(msg_to(o, t, f"/oled/gFillArea 3 {clear} 0", x + 60, y + 75, outlet=1), 0, o.out, 0)
    return t


def oled():
    """The OLED: a relay that all drawing goes through, and the status strip.
    Frames come every 60 ms (120 while the CPU is above 70 %: the OLED's program runs on the same core, and under
    load its messages are lost or late). Each part of the strip is redrawn only when what it shows changed, and the
    screen is flipped (shown) only when something was drawn since the last frame - by the strip, the page rows, the
    views or the text lines. Idle, nothing is sent."""
    o = Canvas("oled", w=1500, h=800)
    o.comment("Relay: draws -> screen dirty; frames every 60 ms (120 when busy): changed strip parts, then a flip if dirty",
              20, 5)
    raw = o.obj("s oscOut", 20, 750)
    # the relay: [s eng-oled] -> oscOut, marking the screen dirty; text lines mark it too
    rl = chain(o, o.obj("r eng-oled", 1300, 30), ["t a b"], 1300, 55)
    o.c(rl, 0, raw, 0)
    dirty = o.obj("v engodirty", 1300, 130)
    one = msg_to(o, rl, "1", 1360, 80, outlet=1)
    o.c(one, 0, dirty, 0)
    for k in range(1, 6):
        o.c(o.obj(f"r screenLine{k}", 1300 + 40 * k, 105 - 15 * (k % 2)), 0, one, 0)
    o.out = o.obj(OSC, 20, 700)
    lb = chain(o, o.obj("loadbang", 20, 30), ["delay 500", "t b b"], 20, 55)
    o.c(msg_to(o, lb, "/oled/gShowInfoBar 3 0", 120, 105, outlet=1), 0, o.out, 0)
    # the frame clock: a delay that re-arms itself, 60 ms or 120 when busy
    tk = o.obj("delay", 200, 105)
    o.c(lb, 0, tk, 0)
    fr = to(o, tk, "t b b b b b b b", 200, 130)
    o.c(to(o, fr, f"expr if(engcpu > {BUSY}, {TICK_BUSY}, {TICK})", 280, 105, outlet=0), 0, tk, 0)
    blink = o.obj("timer", 1100, 130)                      # (REC blinks: 80 ms on, 80 off, as before)
    o.c(lb, 0, blink, 0)
    # 6: first, the positions: MIDI loop ($0-cur) and audio loop playhead ($0-asnap, while it plays)
    o.c(fr, 6, o.obj("s $0-cur", 300, 155), 0)
    asn = chain(o, fr, ["expr (engastate == 3) || (engastate == 4)", "sel 1"], 400, 155, outlet=6)
    o.c(asn, 0, o.obj("s $0-asnap", 400, 205), 0)
    # 5: page tabs (outline each, fill the current one)
    tabs = region(o, fr, 5, "engpage", "0 0 44 8", 450, 230)
    for i in range(len(PAGES)):           # 4 px a page: fits left of the loop bar (x 46)
        o.c(msg_to(o, tabs, f"/oled/gBox 3 {i * 4} 1 3 5 1", 450 + i * 20, 305 + (i % 2) * 20, outlet=0), 0, o.out, 0)
    o.c(msg_to(o, to(o, tabs, "expr engpage * 4", 650, 305), "/oled/gFillArea 3 $1 1 3 5 1", 650, 330), 0, o.out, 0)
    # 4: loop bar 46..93 and the audio loop's line under it (row 7). Its state: the MIDI loop's state, fill width
    # (PLAY / DUB) or blink phase (REC); the audio loop's state and playhead pixel
    o.c(fr, 6, blink, 1)                                   # (with the positions: before any region's state)
    bph = to(o, blink, "expr int($f1 / 80) % 2", 1100, 155)
    o.c(bph, 0, o.obj("v engoblink", 1100, 180), 0)
    sig = ("englstate * 1000000 + if((englstate == 2) || (englstate == 3), max(1, int(48 * englcur / max(1, engllen))),"
           " if(englstate == 1, engoblink, 0)) * 1000 + engastate * 200 + if((engastate == 3) || (engastate == 4),"
           " max(1, int(48 * engaph)), 0)")
    lp = region(o, fr, 4, sig, "44 0 52 8", 200, 230)
    lpb = to(o, lp, "t b b", 200, 305)
    st = chain(o, lpb, ["v englstate", "sel 0 1 2 3 4"], 200, 330, outlet=1)
    box = o.msg("/oled/gBox 3 46 1 48 6 1", 400, 400)
    o.c(box, 0, o.out, 0)
    for i in (1, 2, 3, 4):
        o.c(st, i, box, 0)
    rs = chain(o, st, ["v engoblink", "sel 0"], 200, 400, outlet=1)    # (REC: a full bar, blinking)
    o.c(msg_to(o, rs, "/oled/gFillArea 3 46 1 48 6 1", 200, 450), 0, o.out, 0)
    pp = o.obj("t b", 300, 425)
    o.c(st, 2, pp, 0)
    o.c(st, 3, pp, 0)
    pw = chain(o, pp, ["expr int(48 * englcur / max(1, engllen))", "max 1"], 300, 450)
    o.c(msg_to(o, pw, "/oled/gFillArea 3 46 1 $1 6 1", 300, 500), 0, o.out, 0)
    dm = o.obj("t b", 450, 425)
    o.c(st, 3, dm, 0)
    for q in (1, 2, 3):
        o.c(msg_to(o, dm, f"/oled/gInvertArea 3 {46 + q * 12} 2 1 4", 450 + q * 40, 450), 0, o.out, 0)
    al = chain(o, lpb, ["expr engastate", "sel 2 3 4 1"], 450, 560, outlet=0)
    o.c(msg_to(o, al, "/oled/gFillArea 3 46 7 48 1 1", 450, 600), 0, o.out, 0)
    o.c(msg_to(o, al, "/oled/gFillArea 3 46 7 2 1 1", 650, 600, outlet=3), 0, o.out, 0)
    alp = o.obj("t b", 550, 585)
    o.c(al, 1, alp, 0)
    o.c(al, 2, alp, 0)
    o.c(msg_to(o, chain(o, alp, ["expr max(1, int(48 * engaph))"], 550, 610), "/oled/gFillArea 3 46 7 $1 1 1", 550, 640),
        0, o.out, 0)
    # 3: arp dot at 97
    ar = region(o, fr, 3, "if(engcpushow, -1, engarpon)", "96 0 5 8", 700, 230)
    o.c(msg_to(o, chain(o, ar, ["expr engarpon && (engcpushow == 0)", "sel 1"], 700, 305), "/oled/gFillArea 3 97 2 3 4 1",
               700, 355), 0, o.out, 0)
    # 2: breath meter 102..127
    # (or, while the CPU meter shows - hold low A, turn a knob - "now peak": Pd's CPU time over the last 100 ms
    # and the highest of the last 3 s, % of one core)
    br = region(o, fr, 2, "if(engcpushow, 100000 + engcpuf * 1000 + engcpufpk, max(1, int(25 * engarpbr / 127)))",
                "101 0 27 8", 900, 230)
    bsel = chain(o, br, ["expr engcpushow", "sel 0 1"], 900, 305)
    bt = to(o, bsel, "t b b", 900, 330)
    o.c(msg_to(o, bt, "/oled/gBox 3 102 1 26 6 1", 1000, 355, outlet=1), 0, o.out, 0)
    o.c(msg_to(o, chain(o, bt, ["expr max(1, int(25 * engarpbr / 127))"], 900, 355), "/oled/gFillArea 3 102 2 $1 4 1",
               900, 405), 0, o.out, 0)
    cpx = to(o, bsel, "expr min(99, engcpuf); min(99, engcpufpk)", 1100, 330, outlet=1)
    cpp = o.obj("pack 0 0", 1100, 355)
    o.c(cpx, 1, cpp, 1)
    o.c(cpx, 0, cpp, 0)
    o.c(msg_to(o, cpp, "/oled/gPrintln 3 97 0 8 1 $1 $2", 1100, 380), 0, o.out, 0)
    # 1: (spare)  0: show it, if anything was drawn since the last frame
    fl = chain(o, fr, ["v engodirty", "sel 1", "t b b"], 200, 650, outlet=0)
    o.c(msg_to(o, fl, "0", 300, 675, outlet=1), 0, o.obj("v engodirty", 300, 700), 0)
    o.c(msg_to(o, fl, "/oled/gFlip 3", 200, 700), 0, raw, 0)
    # the whole strip again every 3 s, in case anything else drew over it (a few messages)
    sa = o.obj("s $0-stripall", 120, 205)
    o.c(to(o, msg_to(o, lb, "1", 120, 155, outlet=1), "metro 3000", 120, 180), 0, sa, 0)
    return o


def rows():
    """PLAY-style knob rows: [s $0-gdraw] 'N bar text...' (bar 0..1, or -1 for a plain text row).
    Row N sits where the OS draws text line N (y = 9 + (N-1)*11), so line 5 and the top strip still fit."""
    r = Canvas("screen-rows", w=1200, h=700)
    r.comment("Row N: [N] [bar 37px] text   (PLAY style)  -- or full-width text when bar = -1", 20, 5)
    out = r.obj(OSC, 20, 650)
    rg0 = r.obj("r $0-gdraw", 20, 30)
    rg = r.obj("spigot 1", 20, 42)                 # closed while the scope / loop view is shown
    r.c(rg0, 0, rg, 0)
    r.c(r.obj("r $0-rowson", 120, 30), 0, rg, 1)
    # Throttled, as the strip is: each row keeps its latest message (and a dirty flag); the first change in a quiet
    # moment is drawn at the end of that same moment (so a page, which sends all its rows at once, appears at
    # once), changes within the next 60 ms (120 while the CPU is above 70 %) together when it ends, each row with
    # its latest value. A knob turned sent every move to the screen: ~260 OLED messages a second, 16 shown.
    ti = to(r, rg, "t b a", 20, 55)
    rt = to(r, ti, "route 1 2 3 4 5", 700, 30, outlet=1)
    t = r.obj("t a a", 20, 70)
    for n in range(1, 6):
        x = 700 + (n - 1) * 90
        kn, dn = r.obj("list", x, 105), r.obj("f 0", x + 50, 105)
        st = to(r, rt, "t b a", x, 55, outlet=n - 1)
        r.c(st, 1, kn, 1)
        r.c(msg_to(r, st, "1", x + 50, 80), 0, dn, 1)
        dr = chain(r, r.obj("r $0-rowdraw", x, 130), ["t b"], x, 130)
        r.c(dr, 0, dn, 0)
        go = chain(r, dn, ["sel 1", "t b b"], x + 50, 155)
        r.c(msg_to(r, go, "0", x + 80, 180, outlet=1), 0, dn, 1)
        r.c(go, 0, kn, 0)
        r.c(to(r, kn, f"list prepend {n}", x, 205), 0, t, 0)
    req = chain(r, ti, ["expr engrowbusy", "sel 0 1"], 300, 55)
    now = to(r, req, "t b b", 300, 105)
    to(r, msg_to(r, now, "1", 350, 130, outlet=1), "v engrowbusy", 350, 155)
    to(r, msg_to(r, req, "1", 420, 105, outlet=1), "v engrowpend", 420, 130)
    win = r.obj("delay 60", 300, 230)
    def draw_then_window(src, x, y, outlet=0):
        dt = to(r, src, "t b b", x, y + 25, outlet=outlet)
        to(r, dt, "s $0-rowdraw", x + 60, y + 50, outlet=1)
        r.c(to(r, dt, f"expr if(engcpu > {BUSY}, {TICK_BUSY}, {TICK})", x, y + 50), 0, win, 0)
    d0 = to(r, now, "delay 0", 300, 130)
    draw_then_window(d0, 300, 130)
    wend = chain(r, win, ["expr engrowpend", "sel 1 0"], 300, 255)
    wp = to(r, wend, "t b b", 300, 305)
    to(r, msg_to(r, wp, "0", 360, 330, outlet=1), "v engrowpend", 360, 355)
    draw_then_window(wp, 300, 330)
    to(r, msg_to(r, wend, "0", 450, 305, outlet=1), "v engrowbusy", 450, 330)
    import os
    if os.environ.get("DBG"):
        to(r, rg, "print GDRAW", 200, 30)
    txt = r.obj("list", 400, 130)
    r.c(to(r, t, "list split 2", 400, 80, outlet=1), 1, txt, 1)
    nv = chain(r, t, ["list split 2", "unpack 0 0"], 20, 80)
    to(r, nv, "v enggv", 120, 130, outlet=1)
    nt = to(r, nv, "t b f", 20, 130)
    to(r, nt, "v enggn", 120, 155, outlet=1)
    dr = to(r, nt, "t b b b b", 20, 155)
    # 3: clear the row
    r.c(msg_to(r, to(r, dr, "expr 9 + (enggn - 1) * 11", 600, 180, outlet=3),
               "/oled/gFillArea 3 0 $1 128 11 0", 600, 205), 0, out, 0)
    # 2: number + bar (only when bar >= 0)
    bg = chain(r, dr, ["expr enggv >= 0", "sel 1"], 300, 180, outlet=2)
    bt = to(r, bg, "t b b b", 300, 230)
    nm = to(r, bt, "expr 10 + (enggn - 1) * 11; enggn", 450, 255, outlet=2)
    npk = r.obj("pack 0 0", 450, 280)
    r.c(nm, 1, npk, 1)
    r.c(nm, 0, npk, 0)
    r.c(msg_to(r, npk, "/oled/gPrintln 3 0 $1 8 1 $2", 450, 305), 0, out, 0)
    r.c(msg_to(r, to(r, bt, "expr 10 + (enggn - 1) * 11", 300, 330, outlet=1), "/oled/gBox 3 11 $1 37 8 1", 300, 355), 0, out, 0)
    fw = to(r, bt, "expr int(min(1, max(0, enggv)) * 35); 11 + (enggn - 1) * 11", 150, 380)
    fpk = r.obj("pack 0 0", 150, 405)
    r.c(fw, 1, fpk, 1)
    r.c(fw, 0, fpk, 0)
    r.c(msg_to(r, fpk, "/oled/gFillArea 3 12 $2 $1 6 1", 150, 430), 0, out, 0)
    # 1: text (x 52 next to a bar, x 2 for a plain row)
    pre = to(r, dr, "expr if(enggv >= 0, 52, 2); 10 + (enggn - 1) * 11", 20, 480, outlet=1)
    ppk = r.obj("pack 0 0", 20, 505)
    r.c(pre, 1, ppk, 1)
    r.c(pre, 0, ppk, 0)
    lp = r.obj("list prepend", 20, 555)
    r.c(msg_to(r, ppk, "/oled/gPrintln 3 $1 $2 8 1", 20, 530), 0, lp, 1)
    r.c(dr, 0, txt, 0)
    r.c(txt, 0, lp, 0)
    r.c(to(r, lp, "list trim", 20, 580), 0, out, 0)
    return r


def scope():
    """High G# cycles the screen: pages > SCOPE (live output) > LOOP (audio loop waveform + playhead) > pages.
    Draws rows y 9..52 (the page rows); the top strip and line 5 stay."""
    c = Canvas("scope-view", w=1600, h=1100)
    c.comment("Screen views: 0 pages, 1 scope, 2 audio loop waveform. Waveforms go out as one gWaveform message.", 20, 5)
    out = c.obj(OSC, 20, 1050)
    # next view (the loop view only when there is an audio loop; not on the LIBRARY page)
    nv = chain(c, c.obj("r eng-view-next", 20, 30),
               ["expr if(engpage == 6, 0, if(engview == 0, 1, if((engview == 1) && (engastate >= 2), 2, 0)))"], 20, 55)
    vt = to(c, nv, "t f f f", 20, 80)
    to(c, vt, "v engview", 150, 105, outlet=2)
    to(c, to(c, vt, "== 0", 100, 105, outlet=1), "s $0-rowson", 100, 130)
    vs = to(c, vt, "sel 0 1 2", 20, 130)
    # back to the pages: redraw the page
    back = to(c, vs, "t b b", 20, 155)
    c.c(msg_to(c, back, "/oled/gFillArea 3 0 9 128 44 0", 120, 180, outlet=1), 0, out, 0)
    to(c, to(c, to(c, back, "delay 1", 20, 180), "expr engpage", 20, 205), "s eng-page", 20, 230)
    for i, nm in ((1, "SCOPE"), (2, "LOOP WAVE")):
        to(c, msg_to(c, vs, f"list {nm}  (G# next)", 150 + i * 150, 155, outlet=i), "s $0-toast",
           150 + i * 150, 180)
    # a page key leaves the view
    pk = chain(c, c.obj("r eng-page", 500, 30), ["expr engview > 0", "sel 1"], 500, 55)
    pkt = to(c, pk, "t b b", 500, 105)
    to(c, msg_to(c, pkt, "0", 600, 130, outlet=1), "v engview", 600, 155)
    to(c, msg_to(c, pkt, "1", 500, 130), "s $0-rowson", 500, 155)
    to(c, to(c, to(c, pkt, "delay 1", 650, 130), "expr engpage", 650, 155), "s eng-page", 650, 180)
    # frame clock
    met = c.obj("metro 70", 20, 300)
    c.c(chain(c, c.obj("r $0-rowson", 120, 250), ["== 0"], 120, 275), 0, met, 0)
    fr = chain(c, met, ["expr engview", "sel 1 2"], 20, 325)
    # ---- SCOPE: record 1024 samples, then (next frame) find a rising zero crossing and draw 128 points
    rec = c.obj("tabwrite~ engscope", 400, 400)
    c.c(c.obj("r~ eng-scope", 400, 375), 0, rec, 0)
    sc = c.obj("t b b", 20, 375)
    c.c(fr, 0, sc, 0)
    c.c(sc, 0, rec, 0)                                  # (2) arm the next capture
    zs = to(c, sc, "t b b b b", 120, 400, outlet=1)     # (1) draw the last capture
    setv(c, zs, "engsczero", 0, 300, 425, outlet=3)
    zu = to(c, msg_to(c, zs, "500", 120, 425, outlet=2), "until", 120, 450)
    zi = c.obj("f 1", 120, 475)
    c.c(msg_to(c, zs, "1", 200, 450, outlet=3), 0, zi, 1)
    c.c(zu, 0, zi, 0)
    c.c(to(c, zi, "+ 1", 170, 500), 0, zi, 1)
    zx = chain(c, zi, ["expr if((engsczero == 0) && (engscope[$f1 - 1] < 0) && (engscope[$f1] >= 0), $f1, -1)",
                       "moses 1"], 120, 500)
    to(c, zx, "v engsczero", 170, 550, outlet=1)
    # peak of the window for auto-scaling
    to(c, to(c, zs, "array max engscope", 400, 475, outlet=1), "v engscpk", 400, 500)
    dt = to(c, zs, "t b b b", 20, 625)
    di = c.obj("f", 20, 700)
    c.c(msg_to(c, dt, "0", 100, 650, outlet=2), 0, di, 1)
    c.c(to(c, msg_to(c, dt, "128", 20, 650, outlet=1), "until", 20, 675), 0, di, 0)
    c.c(to(c, di, "+ 1", 70, 725), 0, di, 1)
    yx = to(c, di, "expr $f1; int(min(52, max(10, 31 - 20 * engscope[engsczero + $f1 * 3] / max(0.05, engscpk))))",
            20, 725)
    yv = c.obj("f", 150, 775)
    c.c(yx, 1, yv, 1)
    yt = to(c, yx, "t b f", 20, 750)
    yw = c.obj("tabwrite engscy", 20, 800)
    c.c(yt, 1, yw, 1)
    c.c(yt, 0, yv, 0)
    c.c(yv, 0, yw, 0)
    sd = to(c, dt, "t b b", 300, 650)
    c.c(msg_to(c, sd, "/oled/gFillArea 3 0 9 128 44 0", 400, 675, outlet=1), 0, out, 0)
    send_wave(c, sd, out, 300, 700)
    # ---- LOOP: the layers' overviews (summed, scaled by each layer's gain), mirrored, with the playhead
    lp = c.obj("t b b b b b", 900, 375)
    c.c(fr, 1, lp, 0)
    c.c(lp, 4, c.obj("s $0-asnap", 1000, 400), 0)
    c.c(msg_to(c, lp, "/oled/gFillArea 3 0 9 128 44 0", 1100, 400, outlet=3), 0, out, 0)
    for half, sign, x in ((0, -1, 900), (1, 1, 1150)):
        tt = to(c, lp, "t b b b", x, 450 + half * 300, outlet=2 - half)
        li = c.obj("f", x, 525 + half * 300)
        c.c(msg_to(c, tt, "0", x + 80, 475 + half * 300, outlet=2), 0, li, 1)
        c.c(to(c, msg_to(c, tt, "128", x, 475 + half * 300, outlet=1), "until", x, 500 + half * 300), 0, li, 0)
        c.c(to(c, li, "+ 1", x + 50, 550 + half * 300), 0, li, 1)
        amp = " + ".join(f"engag[{j}] * engov{j}[$f1]" for j in range(6))
        lx = to(c, li, f"expr $f1; int({30 if sign < 0 else 32} {'-' if sign < 0 else '+'} min(1, {amp}) * 20)",
                x, 550 + half * 300)
        lv = c.obj("f", x + 130, 600 + half * 300)
        c.c(lx, 1, lv, 1)
        lt = to(c, lx, "t b f", x, 575 + half * 300)
        lw = c.obj("tabwrite engscy", x, 625 + half * 300)
        c.c(lt, 1, lw, 1)
        c.c(lt, 0, lv, 0)
        c.c(lv, 0, lw, 0)
        send_wave(c, tt, out, x + 150, 650 + half * 300)
    # playhead
    c.c(msg_to(c, to(c, lp, "expr int(engaph * 127)", 1400, 400, outlet=0), "/oled/gInvertArea 3 $1 9 1 44", 1400, 425),
        0, out, 0)
    return c


def send_wave(c, src, out, x, y):
    """engscy (128 y values) -> one /oled/gWaveform message (as the Organelle's own patches do)"""
    g = to(c, to(c, src, "array get engscy", x, y), "list prepend sendtyped /oled/gWaveform ib 3", x, y + 25)
    c.c(to(c, g, "list trim", x, y + 50), 0, out, 0)



def cpu_meter():
    """The CPU meter: Pd's own CPU time ([cputime]) over each second, as a share of one core (Pd's audio runs on
    one), and the peak: the highest second of the last ten. Kept in [v engcpu] / [v engcpupk] (the screen throttle
    reads engcpu). Shown on the ENGINE page, right of the engine's name on row 1, as 'c34 p51', redrawn once a
    second only when it changed, and again after row 1 is redrawn (which clears the row)."""
    c = Canvas("cpu-meter", w=900, h=700)
    c.comment("cputime each second -> engcpu (%), engcpupk (max of the last 10 s) -> ENGINE page row 1", 20, 5)
    met = to(c, msg_to(c, c.obj("loadbang", 20, 30), "1", 20, 55), "metro 1000", 20, 80)
    tb = to(c, met, "t b b", 20, 105)
    ct = c.obj("cputime", 20, 130)
    c.c(tb, 1, ct, 1)                    # read the last second's CPU time ...
    c.c(tb, 0, ct, 0)                    # ... then restart the count
    pc = chain(c, ct, ["expr min(100, int($f1 / 10 + 0.5))", "t b f f"], 20, 155)
    to(c, pc, "v engcpu", 250, 205, outlet=2)
    # the last ten seconds in a ring [array engcpuh]; its max is the peak
    ix = c.obj("f 0", 150, 205)
    c.c(to(c, ix, "+ 1", 190, 230), 0, c.obj("mod 10", 190, 255), 0)
    c.c(len(c.items) - 1, 0, ix, 1)
    tw = c.obj("tabwrite engcpuh", 120, 280)
    c.c(ix, 0, tw, 1)
    pt = to(c, pc, "t f b", 120, 180, outlet=1)
    c.c(pt, 1, ix, 0)                    # index first, then the value
    c.c(pt, 0, tw, 0)
    mx = chain(c, pc, ["array max engcpuh", "t f f"], 20, 305)
    to(c, mx, "v engcpupk", 120, 355, outlet=1)
    # draw: only on the ENGINE page (5) with the rows shown, and only when the text changed
    txt = c.obj("expr engcpu * 1000 + engcpupk", 20, 400)
    c.c(mx, 0, txt, 0)
    ch = chain(c, txt, ["change -1"], 20, 425)
    rr = chain(c, c.obj("r $0-row5", 300, 375), ["route 1", "t b", "delay 0", "t b b"], 300, 400)   # row 1 was redrawn
    c.c(msg_to(c, rr, "set -1", 400, 475, outlet=1), 0, ch, 0)
    c.c(rr, 0, txt, 0)
    go = chain(c, ch, ["expr (engpage == 5) && (engview == 0)", "sel 1", "t b b"], 20, 450)
    out = c.obj(OSC, 20, 650)
    c.c(msg_to(c, go, "/oled/gFillArea 3 84 9 44 10 0", 200, 525, outlet=1), 0, out, 0)
    dr = to(c, go, "expr engcpu; engcpupk", 20, 525)
    pp = c.obj("pack 0 0", 20, 550)
    c.c(dr, 1, pp, 1)
    c.c(dr, 0, pp, 0)
    c.c(msg_to(c, pp, "/oled/gPrintln 3 86 10 8 1 c$1 p$2", 20, 600), 0, out, 0)
    # the fast one, for the strip: every 100 ms (a short spike isn't averaged away over a second), and the highest
    # 100 ms of the last 3 s (a ring of 30 in [array engcpufh])
    fm = to(c, msg_to(c, c.obj("loadbang", 500, 30), "1", 500, 55), "metro 100", 500, 80)
    ft = to(c, fm, "t b b", 500, 105)
    fct = c.obj("cputime", 500, 130)
    c.c(ft, 1, fct, 1)
    c.c(ft, 0, fct, 0)
    fpc = chain(c, fct, ["expr min(100, int($f1 + 0.5))", "t b f f"], 500, 155)   # (ms of CPU in 100 ms = %)
    to(c, fpc, "v engcpuf", 700, 205, outlet=2)
    fix = c.obj("f 0", 620, 205)
    c.c(to(c, fix, "+ 1", 660, 230), 0, c.obj("mod 30", 660, 255), 0)
    c.c(len(c.items) - 1, 0, fix, 1)
    ftw = c.obj("tabwrite engcpufh", 600, 280)
    c.c(fix, 0, ftw, 1)
    fpt = to(c, fpc, "t f b", 600, 180, outlet=1)
    c.c(fpt, 1, fix, 0)
    c.c(fpt, 0, ftw, 0)
    to(c, chain(c, fpc, ["array max engcpufh", "t f f"], 500, 305), "v engcpufpk", 600, 355, outlet=1)
    return c
