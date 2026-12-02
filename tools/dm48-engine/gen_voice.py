"""voice.pd: one host voice. Note allocation data in, engine loaded dynamically into [pd $0-slot]."""
import os
from pdgen import Canvas

BEND = "engbend"   # semitones per internal channel (no hyphens: used in [expr])
JUST = "engjust"   # just-intonation offsets per pitch class


def build(out_dir):
    v = Canvas(w=1200, h=1050)
    v.comment("Host voice. Input from [poly]: 'key vel', key = channel * 128 + note.", 20, 5)
    v.comment("Internal channels: 17 * loop layer + MIDI channel (0 = Organelle keys). Master = 17 * layer + 1.", 20, 22)
    i_in = v.obj("inlet", 20, 50)
    unp = v.obj("unpack 0 0", 20, 75)
    v.c(i_in, 0, unp, 0)
    velf = v.obj("f", 20, 125)
    keyt = v.obj("t b f", 110, 100)
    v.c(unp, 1, velf, 1)
    v.c(unp, 0, keyt, 0)
    split = v.obj("expr int($f1 / 128); $f1 % 128", 160, 125)
    v.c(keyt, 1, split, 0)
    v.c(keyt, 0, velf, 0)
    # which voices play a channel: [array engchmask] holds, per channel, a bit per voice (this one: $1, its number
    # in [clone -s 1]) for the channel it last played. process() sends a bend, breath or timbre straight to the one
    # voice on its channel (inlet 2), and broadcasts only when there are several (or a master-channel bend)
    vbit = "pow(2, $1 - 1)"
    chg = v.obj("expr if($f1 != $f2, $f1, -1)", 1000, 150)
    prevch = v.obj("f 0", 1100, 175)                                         # (all voices start on channel 0)
    sct = v.obj("t f b", 1000, 125)
    v.c(split, 0, sct, 0)
    v.c(sct, 1, prevch, 0)                       # first the channel it was on (into chg and reg) ...
    v.c(sct, 0, chg, 0)                          # ... then the one it is on now
    v.c(prevch, 0, chg, 1)
    chm = v.obj("moses 0", 1000, 175)
    v.c(chg, 0, chm, 0)
    cht = v.obj("t f f", 1000, 200)
    v.c(chm, 1, cht, 0)
    v.c(cht, 0, prevch, 1)                                                   # (last: the new one is the old one)
    # (expr: right to left, so each tabwrite gets its index before its value) new channel: bit set; old: cleared
    reg = v.obj(f"expr engchmask[$f2] - (int(engchmask[$f2]) & int({vbit})); $f2; "
                f"int(engchmask[$f1]) | int({vbit}); $f1", 1000, 250)
    v.c(prevch, 0, reg, 1)
    v.c(cht, 1, reg, 0)
    two_old, two_new = v.obj("tabwrite engchmask", 1000, 300), v.obj("tabwrite engchmask", 1150, 300)
    v.c(reg, 3, two_new, 1)
    v.c(reg, 2, two_new, 0)
    v.c(reg, 1, two_old, 1)
    v.c(reg, 0, two_old, 0)
    # at load every voice is on channel 0
    lb0 = chain_(v, v.obj("loadbang", 1100, 100), [f"expr int(engchmask[0]) | int({vbit})", "tabwrite engchmask"],
                 1100, 125)
    i_route = chain_(v, v.obj("inlet", 600, 50), ["route 0 1 2"], 600, 75)   # routed: 0 bend, 1 breath, 2 timbre
    sel0 = v.obj("sel 0", 20, 150)
    vm = v.obj("moses 0", 20, 137)            # velocity < 0 = legato: the voice moves to the new key, no new attack
    v.c(velf, 0, vm, 0)
    v.c(vm, 1, sel0, 0)

    # outputs to the engine (via sends that the dynamic slot listens to)
    # to the engines (gen_voice.history): a jump (ms 0: a new note's pitch, the timbre reset) goes in on its own
    s_pitch, s_level, s_timb = (v.obj("t a a a", 20 + i * 130, 840) for i in range(3))
    j_pitch, j_timb = v.obj("t a a a", 20, 815), v.obj("t a a a", 280, 815)

    # --- note on
    on_t = v.obj("t b f b", 80, 180)
    v.c(sel0, 1, on_t, 0)
    act1 = v.msg("1", 160, 210)
    v.c(on_t, 2, act1, 0)
    stopm = v.msg("stop", 200, 210)
    v.c(on_t, 2, stopm, 0)
    tbr = v.msg("0.5 0", 250, 210)
    v.c(on_t, 2, tbr, 0)
    v.c(tbr, 0, j_timb, 0)
    velc = v.obj("expr pow($f1 / 127, $f2)", 80, 240)
    v.c(on_t, 1, velc, 0)
    v.c(v.obj("r eng-curve", 220, 240), 0, velc, 1)
    # every level change goes through the shaper below as "level ms" (ms < 0: go there in -ms, no Release limit)
    s_lvq = v.obj("unpack 0 0", 80, 295)                      # (the level shaper's input)
    lvon = v.msg("$1 -4", 80, 270)
    v.c(velc, 0, lvon, 0)
    v.c(lvon, 0, s_lvq, 0)
    PITCH = (f"expr $f2 + $f3 + {BEND}[$f1] + ($f1 != 17 * int($f1 / 17) + 1) * {BEND}[17 * int($f1 / 17) + 1]"
             f" + {JUST}[($f2 - $f4 + 120) % 12]")
    chA = v.obj("f", 20, 270)
    v.c(on_t, 0, chA, 0)
    pA = v.obj(PITCH, 20, 300)
    v.c(chA, 0, pA, 0)
    # glide (portamento). Every note start is kept in a 16-entry buffer (pitch, time, still held).
    # A new note looks back at the notes started more than 30 ms ago (not its own chord) and glides from
    # the nearest one (polyphonic: a chord slides into the next chord) or from the latest one ("From last").
    # "Glide legato" only uses notes that are still held. No source or Glide 0: "P 0" (time 0 = a new note).
    pt3 = v.obj("t f f f", 20, 315)
    v.c(pA, 0, pt3, 0)
    clk = v.obj("timer", 700, 300)                           # logical time since load (all voices agree)
    v.c(v.obj("loadbang", 700, 275), 0, clk, 0)
    srt = v.obj("t b b b f", 300, 300)
    v.c(pt3, 2, srt, 0)
    v.c(srt, 3, v.obj("v engsP", 400, 325), 0)
    v.c(srt, 2, clk, 1)
    v.c(clk, 0, v.obj("v engnow", 700, 325), 0)
    for i, (nm, val) in enumerate((("engsbd", 1e9), ("engsbp", -1), ("engslt", -1), ("engslp", -1))):
        mm = v.msg(str(val), 480 + i * 60, 325)
        v.c(srt, 1, mm, 0)
        v.c(mm, 0, v.obj(f"v {nm}", 480 + i * 60, 350), 0)
    lpn = v.obj("until", 300, 350)
    m16 = v.msg("16", 300, 325)
    v.c(srt, 0, m16, 0)
    v.c(m16, 0, lpn, 0)
    cnt = v.obj("f", 300, 375)
    v.c(lpn, 0, cnt, 0)
    inc = v.obj("+ 1", 340, 375)
    v.c(cnt, 0, inc, 0)
    v.c(inc, 0, cnt, 1)
    m0 = v.msg("0", 360, 325)
    v.c(srt, 1, m0, 0)
    v.c(m0, 0, cnt, 1)
    OK = ("((engpbuft[$f1] > 0) && (engnow - engpbuft[$f1] > 30) && (engnow - engpbuft[$f1] < 20000) && "
          "((enggwhen == 0) || (engpbufh[$f1] > 0)))")
    D = "(abs(engpbuf[$f1] - engsP) + (engnow - engpbuft[$f1]) / 1000)"     # + 1 semitone per second: recent chord first
    sx = v.obj(f"expr if({OK} && ({D} < engsbd), {D}, engsbd); if({OK} && ({D} < engsbd), engpbuf[$f1], engsbp); "
               f"if({OK} && (engpbuft[$f1] > engslt), engpbuft[$f1], engslt); "
               f"if({OK} && (engpbuft[$f1] > engslt), engpbuf[$f1], engslp)", 300, 400)
    v.c(cnt, 0, sx, 0)
    for i, nm in enumerate(("engsbd", "engsbp", "engslt", "engslp")):
        v.c(sx, i, v.obj(f"v {nm}", 300 + i * 70, 425), 0)
    gx = v.obj("expr if(enggfrom, engslp, engsbp) >= 0 && (engglide > 0); if(enggfrom, engslp, engsbp); $f1", 20, 365)
    v.c(pt3, 1, gx, 0)
    gpk = v.obj("pack 0 0 0", 20, 390)
    v.c(gx, 2, gpk, 2)
    v.c(gx, 1, gpk, 1)
    v.c(gx, 0, gpk, 0)
    gsel = v.obj("route 0 1", 20, 415)
    v.c(gpk, 0, gsel, 0)
    nog = v.msg("$2 0", 20, 440)
    v.c(gsel, 0, nog, 0)
    v.c(nog, 0, j_pitch, 0)
    gmsg = v.obj("expr $f1; $f2; engglide", 120, 440)
    v.c(gsel, 1, gmsg, 0)
    gp2 = v.obj("pack 0 0 0", 120, 465)
    for k in (2, 1, 0):
        v.c(gmsg, k, gp2, k)
    gmt = v.obj("t l l", 120, 490)                          # the jump to the source, then the glide
    v.c(gp2, 0, gmt, 0)
    v.c(v.msg("$1 0", 170, 515), 0, j_pitch, 0)
    v.c(gmt, 1, len(v.items) - 1, 0)
    gm = v.msg("$2 $3", 120, 515)
    v.c(gmt, 0, gm, 0)
    v.c(gm, 0, s_pitch, 0)
    gtim = v.obj("timer", 300, 515)
    gleft = v.obj("expr max(5, $f2 - $f1)", 300, 540)
    v.c(gtim, 0, gleft, 0)
    glen = v.obj("expr $f1 * engglide", 200, 515)            # glide length, for bends during the glide
    v.c(glen, 0, gleft, 1)
    v.c(gx, 0, glen, 0)
    # store this note in the buffer, remember its slot (cleared at note-off), restart the glide clock
    pst = v.obj("t f b b", 20, 540)
    v.c(pt3, 0, pst, 0)
    v.c(pst, 2, gtim, 0)
    myidx = v.obj("f -1", 100, 615)
    slot = v.obj("expr engpidx; (engpidx + 1) % 16", 100, 565)
    v.c(pst, 1, slot, 0)
    v.c(slot, 1, v.obj("v engpidx", 220, 590), 0)
    v.c(slot, 0, myidx, 1)
    myidx2 = v.obj("f -1", 220, 640)
    v.c(slot, 0, myidx2, 1)
    wt = v.obj("t f f f", 100, 590)
    v.c(slot, 0, wt, 0)
    for i, (tb, src) in enumerate((("engpbufh", "1"), ("engpbuft", "engnow"))):
        tw = v.obj(f"tabwrite {tb}", 300 + i * 120, 640)
        v.c(wt, 1 + i, tw, 1)
        ex = v.obj(f"expr {src}", 300 + i * 120, 615)
        v.c(wt, 1 + i, ex, 0)
        v.c(ex, 0, tw, 0)
    twp = v.obj("tabwrite engpbuf", 20, 640)
    v.c(wt, 0, twp, 1)
    v.c(pst, 0, twp, 0)
    v.c(pst, 0, v.obj("v englastp", 20, 615), 0)
    # --- note off
    off_t = v.obj("t b b", 20, 380)
    v.c(sel0, 0, off_t, 0)
    hof = v.obj("t b f", 160, 690)
    v.c(off_t, 1, myidx, 0)
    v.c(myidx, 0, hof, 0)
    hw = v.obj("tabwrite engpbufh", 160, 740)
    v.c(hof, 1, hw, 1)
    hz = v.msg("0", 160, 715)
    v.c(hof, 0, hz, 0)
    v.c(hz, 0, hw, 0)
    act0 = v.msg("0", 120, 410)
    v.c(off_t, 1, act0, 0)
    # note-off: fade to 0 at the Release rate, then switch the voice off once the fade is done
    offt2 = v.obj("t b b", 20, 410)
    v.c(off_t, 0, offt2, 0)
    lvoff = v.msg("0 10", 60, 440)
    v.c(offt2, 1, lvoff, 0)
    v.c(lvoff, 0, s_lvq, 0)
    lastms = v.obj("f", 20, 470)
    v.c(offt2, 0, lastms, 0)
    pad = v.obj("+ 50", 110, 470)
    v.c(lastms, 0, pad, 0)
    dly = v.obj("delay 200", 110, 500)
    v.c(pad, 0, dly, 0)
    v.c(stopm, 0, dly, 0)
    swoff = v.msg("0", 110, 530)
    v.c(dly, 0, swoff, 0)

    # active flag -> the engines in this voice ([r $0-act]: 1 while the note sounds or releases)
    actf = v.obj("f 0", 410, 780)
    v.c(act1, 0, actf, 0)
    v.c(swoff, 0, actf, 0)
    v.c(actf, 0, v.obj("s $0-act", 410, 805), 0)
    # --- bend updates
    rb = v.obj("r eng-bend", 450, 50)
    bf = v.obj("expr ($f1 == $f2) || ($f1 == 17 * int($f2 / 17) + 1)", 450, 75)
    v.c(rb, 0, bf, 0)
    bs = v.obj("sel 1", 450, 100)
    chB = v.obj("f", 450, 125)
    v.c(i_route, 0, chB, 0)                      # (routed: on this voice's channel - no test needed)
    v.c(bf, 0, bs, 0)
    v.c(bs, 0, chB, 0)
    pB = v.obj(PITCH, 450, 150)
    v.c(chB, 0, pB, 0)
    pbt = v.obj("t f f f b", 450, 175)
    v.c(pB, 0, pbt, 0)
    # time left of the glide, for the bend: max(5, length - elapsed). A length of 5 ms or less (Glide off)
    # always gives 5: the clock isn't read then
    gsp = v.obj("spigot", 560, 175)
    v.c(pbt, 3, gsp, 0)
    v.c(gsp, 0, gtim, 1)                       # elapsed since the glide started -> time left
    bpk = v.obj("pack 0 0", 450, 225)
    v.c(gleft, 0, bpk, 1)
    v.c(pbt, 1, v.obj("v englastp", 560, 200), 0)
    # legato / bend: the buffer keeps this voice's current pitch
    # (its slot, and whether it has one, are set at note-on: a bend only writes)
    bsp = v.obj("spigot", 650, 225)
    v.c(pbt, 2, bsp, 0)
    bwr = v.obj("tabwrite engpbuf", 650, 250)
    v.c(bsp, 0, bwr, 0)
    v.c(slot, 0, bwr, 1)
    v.c(to_(v, slot, ">= 0", 720, 200), 0, bsp, 1)
    v.c(pbt, 0, bpk, 0)
    v.c(bpk, 0, s_pitch, 0)
    # legato (velocity < 0): the key has changed (channel/note already updated) - glide there without a new attack
    lgt = v.obj("t b b", 300, 150)
    v.c(vm, 0, lgt, 0)
    lg = v.obj("expr max(5, engglide)", 360, 175)
    v.c(lgt, 1, lg, 0)
    v.c(lg, 0, gleft, 1)
    v.c(lgt, 1, gtim, 0)
    v.c(lgt, 0, chB, 0)
    for src in (glen, lg):                     # the glide length, as gleft gets it
        gl = to_(v, src, "> 5", 600, 150)
        glt = to_(v, gl, "t f f", 600, 160)
        v.c(glt, 1, gsp, 1)
        v.c(msg_(v, to_(v, glt, "sel 0", 640, 170), "5", 640, 180), 0, bpk, 1)
    for r, inl in (("r eng-octave", 2), ("r eng-key", 3)):
        o = v.obj(r, 800 + inl * 100, 125)
        v.c(o, 0, pA, inl)
        v.c(o, 0, pB, inl)

    # --- breath "ch note value" (note -1 = whole channel)
    rbr = v.obj("r eng-breath", 450, 230)
    # (raw 0..127 in: the breath curve applied here, where the value is read anyway)
    brx = v.obj("expr if(($f1 == $f4) && (($f2 < 0) || ($f2 == $f5)) && $f6, pow($f3 / 127, engcurve), -1)", 450, 255)
    v.c(rbr, 0, brx, 0)
    v.c(i_route, 1, brx, 0)                       # (or routed to this voice alone)
    brm = v.obj("moses 0", 450, 280)
    v.c(brx, 0, brm, 0)
    brmsg = v.msg("$1 15", 510, 305)
    v.c(brm, 1, brmsg, 0)
    v.c(brmsg, 0, s_lvq, 0)
    # --- level shaper. Release caps how fast the level may fall: a drop of d takes at least d * Release ms.
    # The DM48X fades breath to 0 before its note-off, so without this Release had nothing left to fade.
    # Now a breath that stops fades out over Release; a breath that falls slower is followed as is.
    # Rises keep their own time. Tracks where the engine's line~ is, so a new value starts from there.
    # In one [expr] (it evaluates and sends its outputs right to left, one at a time): CUR, where the line~ is now,
    # goes straight into its own start inlet ($f4), so the duration (evaluated next) reads it there instead of
    # working it out again; the duration goes into $f6, the target into $f5. Same arithmetic as before, fewer steps:
    # each breath message is on its way to the engine sooner.
    lu = s_lvq
    CUR = "if($f3 >= $f6, $f5, $f4 + ($f5 - $f4) * $f3 / max(1, $f6))"
    lx = v.obj(f"expr $f1; if($f2 < 0, -$f2, if($f1 >= $f4, $f2, max($f2, ($f4 - $f1) * $f7))); {CUR}", 20, 950)
    v.c(lu, 1, lx, 1)
    lt = v.obj("t f b", 20, 900)
    v.c(lu, 0, lt, 0)
    tmr = v.obj("timer", 120, 925)
    v.c(lt, 1, tmr, 1)
    v.c(tmr, 0, lx, 2)
    v.c(lt, 0, lx, 0)
    v.c(lx, 2, lx, 3)                      # start = where the line~ is now
    v.c(lx, 1, lx, 5)                      # duration
    v.c(lx, 1, lastms, 1)
    lpk = v.obj("pack 0 0", 20, 1000)
    v.c(lx, 1, lpk, 1)
    lt2 = v.obj("t f f b", 20, 975)
    v.c(lx, 0, lt2, 0)
    v.c(lt2, 2, tmr, 0)                    # restart the clock
    v.c(lt2, 1, lx, 4)                     # target
    v.c(lt2, 0, lpk, 0)
    v.c(lpk, 0, s_level, 0)
    rel = v.obj("r eng-release", 300, 925)
    v.c(rel, 0, lx, 6)
    r200 = v.msg("200", 400, 925)
    v.c(v.obj("loadbang", 400, 900), 0, r200, 0)
    v.c(r200, 0, lx, 6)
    # --- timbre "ch value"
    rtb = v.obj("r eng-timbre", 450, 350)
    tbx = v.obj("expr if(($f1 == $f3) && $f4, $f2 / 127, -1)", 450, 375)   # (CC 74 0..127 in)
    v.c(rtb, 0, tbx, 0)
    v.c(i_route, 2, tbx, 0)                       # (or routed to this voice alone)
    tbm = v.obj("moses 0", 450, 400)
    v.c(tbx, 0, tbm, 0)
    tbmsg = v.msg("$1 20", 510, 425)
    v.c(tbm, 1, tbmsg, 0)
    v.c(tbmsg, 0, s_timb, 0)

    for dst, inl in ((chA, 1), (chB, 1), (bf, 1), (brx, 3), (tbx, 2)):
        v.c(split, 0, dst, inl)
    for dst, inl in ((pA, 1), (pB, 1), (brx, 4)):
        v.c(split, 1, dst, inl)
    for g in (act1, act0):
        v.c(g, 0, brx, 5)
        v.c(g, 0, tbx, 3)

    # --- every engine is created once, at start-up, inside [pd $0-eng] (one [ehost] per engine).
    # Only the selected one runs (switch~); switching fades 15 ms out, then 15 ms in - nothing is created while
    # you play, so Pd never has to rebuild its DSP graph mid-performance.
    rc = v.obj("r eng-clear", 700, 450)
    idf = v.obj("f $0", 700, 475)
    v.c(rc, 0, idf, 0)
    v.c(idf, 0, v.msg("; pd-$1-eng clear", 700, 500), 0)
    ra = v.obj("r eng-add", 900, 450)                       # "index engines/NAME"
    at = v.obj("t a b", 900, 475)
    v.c(ra, 0, at, 0)
    idf2 = v.obj("f $0", 1000, 500)
    v.c(at, 1, idf2, 0)
    lp = v.obj("list prepend", 900, 525)
    v.c(idf2, 0, lp, 1)
    v.c(at, 0, lp, 0)
    v.c(lp, 0, v.msg("; pd-$1-eng obj 10 10 ehost $1 $3 $2", 900, 550), 0)
    v.sub(Canvas("$0-eng", w=500, h=300), 700, 600)
    v.c(v.obj("catch~ $0-out", 20, 870), 0, v.obj("outlet~", 20, 895), 0)
    history(v, ((s_pitch, j_pitch), (s_level, None), (s_timb, j_timb)))
    v.save(os.path.join(out_dir, "voice.pd"))


def history(v, fronts):
    """The voice's messages to its engines ('value ms' on pitch, level, timbre), and what an engine that opens
    replays. They go to [s $0-pitch] / -level / -timbre, where only the engine that runs for the selection listens
    (ehost: a spigot). Each input keeps its last jump (ms 0: they come in on their own) and the last two messages
    after it, each tagged with the voice's epoch: [v $0-ep], counting the voice's engines' closings (an engine
    notes the epoch when it closes, and the epoch moves on). An engine that opens sends '$0-replay closed-at
    index' and gets back, on [s $0-rp] as 'index input value ms', those kept from a later epoch, in order: its
    [line~]s end up where all the messages would have left them (a switched-off line~ holds the value of its last
    jump and the target and time of its last message; Steel's breath attack compares a level with the one
    before). The jump goes as 'value -1' (a line~ jumps on any time <= 0): no strike (Glint strikes on ms 0). The
    voice never sends a level jump. Per message: a tag and two list stores."""
    X0, Y0 = 1300, 20
    v.comment("history: what an engine that opens replays (gen_voice.history)", X0, Y0)
    ep = v.obj("f 0", X0, Y0 + 30)                           # the epoch: [r $0-close] reads it, then moves on
    ept = v.obj("t f f", X0, Y0 + 80)
    v.c(v.obj("r $0-close", X0, Y0 + 5), 0, ep, 0)
    v.c(ep, 0, ept, 0)
    epn = v.obj("+ 1", X0 + 60, Y0 + 55)
    v.c(ept, 0, epn, 0)
    v.c(epn, 0, ep, 1)
    v.c(ept, 1, v.obj("v $0-ep", X0 + 100, Y0 + 80), 0)    # (the closing engine's: closed at this epoch)
    rq = v.obj("r $0-replay", X0 + 600, Y0 + 30)            # 'closed-at index'
    rqu = v.obj("unpack f f", X0 + 600, Y0 + 55)
    v.c(rq, 0, rqu, 0)
    rqt = v.obj("t b f", X0 + 600, Y0 + 80)                  # (the closed-at epoch stored first)
    v.c(rqu, 0, rqt, 0)
    out = v.obj("s $0-rp", X0 + 600, Y0 + 650)
    # where messages go: the selected engine's own name ('voice-id engine-index'), and the fade names while the
    # count of engines fading out is above 0
    selid = chain_(v, v.obj("r eng-esel", X0 + 900, Y0 + 30), ["list prepend $0"], X0 + 900, Y0 + 55)
    fca = v.obj("+ 0", X0 + 1050, Y0 + 80)                  # (+1 / -1 from the ehosts: the running count)
    v.c(v.obj("r $0-fade", X0 + 1050, Y0 + 30), 0, fca, 0)
    v.c(fca, 0, fca, 1)
    fcount = v.obj("> 0", X0 + 1050, Y0 + 105)
    v.c(fca, 0, fcount, 0)
    for i, ((front, jfront), nm) in enumerate(zip(fronts, ("pitch", "level", "timbre"))):
        x, y = X0 + i * 330, Y0 + 120
        # a message (its front: 't a a a'): kept, then to the selected engine, and to the fading ones while any fade
        direct = v.obj("send", x, y + 75)                  # (the selected engine's name, set below)
        fsp = v.obj("spigot", x + 60, y + 75)
        v.c(fsp, 0, v.obj(f"s $0-{nm}f", x + 60, y + 100), 0)
        v.c(fcount, 0, fsp, 1)
        v.c(msg_(v, selid, f"symbol $1-{nm}-$2", x + 120, y + 75), 0, direct, 1)
        kj, kp, kl = (v.obj("list", x + 100 + k * 70, y + 275) for k in range(3))
        sq = v.obj("list prepend 0", x + 100, y + 25)
        v.c(epn, 0, sq, 1)
        if nm == "level":
            # (two kept: Steel's breath attack compares a level with the one before; kl's old contents move to kp)
            lt = v.obj("t a b", x + 100, y + 50)
            v.c(sq, 0, lt, 0)
            sh = v.obj("list", x + 160, y + 75)
            v.c(lt, 1, sh, 0)
            v.c(sh, 0, kp, 1)
            v.c(lt, 0, kl, 1)
            v.c(lt, 0, sh, 1)
        else:
            # (one: a line~ ends up where its last jump and its last message leave it)
            v.c(sq, 0, kl, 1)
        for fr in (front,) + ((jfront,) if jfront is not None else ()):
            v.c(fr, 1, direct, 0)
            v.c(fr, 0, fsp, 0)
        v.c(front, 2, sq, 0)
        if jfront is not None:
            # a jump: kept; the messages after it emptied
            jq = v.obj("list prepend 0", x + 100, y + 150)
            v.c(jfront, 2, jq, 0)
            v.c(epn, 0, jq, 1)
            jb = v.obj("t a b", x + 100, y + 175)
            v.c(jq, 0, jb, 0)
            em = v.msg("list", x + 160, y + 200)
            v.c(jb, 1, em, 0)
            for k in (kp, kl):
                v.c(em, 0, k, 1)
            v.c(jb, 0, kj, 1)
        # replay: each kept message (in order: jump, then the two after it) from a later epoch than closed-at
        rt = v.obj("t b b b", x, y + 325)
        v.c(rqt, 0, rt, 0)
        for k, (kk, jump) in enumerate(((kj, True), (kp, False), (kl, False))):
            xx = x + k * 100
            v.c(rt, 2 - k, kk, 0)
            rb = v.obj("route bang", xx, y + 350)
            v.c(kk, 0, rb, 0)
            sp = v.obj("list split 1", xx, y + 375)
            v.c(rb, 1, sp, 0)
            keep = v.obj("list", xx + 50, y + 425)
            v.c(sp, 1, keep, 1)                               # (the message first, then its epoch)
            after = v.obj(">", xx, y + 400)
            v.c(sp, 0, after, 0)
            v.c(rqt, 1, after, 1)
            s1 = v.obj("sel 1", xx, y + 425)
            v.c(after, 0, s1, 0)
            v.c(s1, 0, keep, 0)
            ap = v.obj("list append", xx + 50, y + 450)
            v.c(keep, 0, ap, 0)
            v.c(rqu, 1, ap, 1)
            msg = v.msg(f"$3 {i} $1 -1" if jump else f"$3 {i} $1 $2", xx + 50, y + 475)
            v.c(ap, 0, msg, 0)
            v.c(msg, 0, out, 0)


def chain_(c, src, texts, x, y, outlet=0):
    prev, o = src, outlet
    for i, t in enumerate(texts):
        n = c.obj(t, x, y + i * 25)
        c.c(prev, o, n, 0)
        prev, o = n, 0
    return prev


def msg_(c, src, text, x, y, outlet=0):
    n = c.msg(text, x, y)
    c.c(src, outlet, n, 0)
    return n


def to_(c, src, text, x, y, outlet=0):
    n = c.obj(text, x, y)
    c.c(src, outlet, n, 0)
    return n


def build_ehost(out_dir):
    """ehost.pd: one engine inside a voice.  Args: voice-id, engines/NAME, index."""
    h = Canvas(w=900, h=520)
    h.comment("One engine in one voice. Runs (switch~) only while it is the selected engine (eng-esel) and the voice "
              "sounds. Selected: waits 15 ms (the old engine fades out), then fades in over 15 ms.", 20, 5)
    eng = h.obj("$2 eng", 20, 90)
    # The voice's messages reach only the engine that runs for the selection: the selected one hears its own name
    # ([r $1-pitch-$3] ..., the voice sends there alone), one fading out after a switch hears [r $1-pitchf] ...
    # through a spigot open while it fades (the voice sends there only while some engine fades). The other engines
    # are switched off and hear nothing: a switched-off [vline~] queues every message it gets and never plays them
    # out, and a message heard by 14 engines costs 14 times. Closed, an engine notes the voice's epoch; opening, it
    # asks the voice for what came after (see gen_voice.history), so it ends up as if it had received everything.
    fades = []
    for i, nm in enumerate(("pitch", "level", "timbre")):
        h.c(h.obj(f"r $1-{nm}-$3", 20 + i * 100, 25), 0, eng, i)
        sp = h.obj("spigot", 20 + i * 100, 65)
        h.c(h.obj(f"r $1-{nm}f", 20 + i * 100, 45), 0, sp, 0)
        h.c(sp, 0, eng, i)
        fades.append(sp)
    rpl = chain_(h, h.obj("r $1-rp", 320, 25), ["route $3", "route 0 1 2"], 320, 50)
    for i in range(3):
        h.c(rpl, i, eng, i)
    g = h.obj("*~", 20, 140)
    h.c(eng, 0, g, 0)
    gl = h.obj("line~", 120, 115)
    h.c(gl, 0, g, 1)
    h.c(g, 0, h.obj("throw~ $1-out", 20, 170), 0)
    # stored state, read in order by the recompute below: act (voice sounds), sel, fading
    a2, s2, f2 = h.obj("f 0", 400, 340), h.obj("f 0", 450, 340), h.obj("f 0", 500, 340)
    rec = h.obj("t b b b", 400, 315)
    ex = h.obj("expr $f1 && ($f2 || $f3)", 400, 390)
    h.c(rec, 2, f2, 0)
    h.c(rec, 1, s2, 0)
    h.c(rec, 0, a2, 0)
    h.c(f2, 0, ex, 2)
    h.c(s2, 0, ex, 1)
    h.c(a2, 0, ex, 0)
    h.c(ex, 0, h.obj("switch~", 400, 415), 0)
    # the gates: open while selected or fading (recomputed with the switch~: rec's outlets fire right to left)
    oe = h.obj("expr $f1 || $f2", 560, 390)
    h.c(f2, 0, oe, 1)
    h.c(s2, 0, oe, 0)
    ot = chain_(h, oe, ["change -1", "t f f"], 560, 415)
    # fading (deselected, still running): its fade receivers open, and the voice told (it counts the fading ones)
    fo = h.obj("expr ($f1 == 0) && $f2", 760, 390)
    h.c(f2, 0, fo, 1)
    h.c(s2, 0, fo, 0)
    fot = chain_(h, fo, ["change 0", "t f f"], 760, 415)
    for sp in fades:
        h.c(fot, 1, sp, 1)
    fsel = chain_(h, fot, ["sel 1 0"], 760, 465)
    fup, fdown, fsend = h.msg("1", 760, 490), h.msg("-1", 800, 490), h.obj("s $1-fade", 760, 515)
    h.c(fsel, 0, fup, 0)
    h.c(fsel, 1, fdown, 0)
    h.c(fup, 0, fsend, 0)
    h.c(fdown, 0, fsend, 0)
    oc = h.obj("sel 1 0", 560, 465)
    h.c(ot, 0, oc, 0)
    closed = h.obj("f -1", 560, 515)                                     # (never closed: everything kept)
    cl = h.obj("t b b", 640, 490)
    h.c(oc, 1, cl, 0)
    h.c(h.msg("bang", 700, 490), 0, h.obj("s $1-close", 700, 515), 0)
    h.c(cl, 1, len(h.items) - 2, 0)                                      # closing: the epoch moves on ...
    h.c(to_(h, cl, "v $1-ep", 640, 515), 0, closed, 1)                    # ... and this engine closed at it
    h.c(oc, 0, closed, 0)                                                # opening: what came after it, replayed
    h.c(to_(h, closed, "pack f $3", 560, 540), 0, h.obj("s $1-replay", 560, 565), 0)
    # voice on/off
    at = h.obj("t b f", 400, 65)
    h.c(h.obj("r $1-act", 400, 40), 0, at, 0)
    h.c(at, 1, a2, 1)
    h.c(at, 0, rec, 0)
    # selection
    sx = h.obj("== $3", 550, 40)
    h.c(h.obj("r eng-esel", 550, 15), 0, sx, 0)
    sc = h.obj("change -1", 550, 65)
    h.c(sx, 0, sc, 0)
    st = h.obj("t b f f", 550, 90)
    h.c(sc, 0, st, 0)
    h.c(st, 2, s2, 1)
    ss = h.obj("sel 1 0", 550, 115)
    h.c(st, 1, ss, 0)
    h.c(st, 0, rec, 0)
    # selected: no fading flag, fade in after 15 ms
    sel_t = h.obj("t b b b", 550, 140)
    h.c(ss, 0, sel_t, 0)
    dout = h.obj("delay 20", 750, 190)
    stp = h.msg("stop", 650, 165)
    h.c(sel_t, 2, stp, 0)
    h.c(stp, 0, dout, 0)
    z = h.msg("0", 600, 165)
    h.c(sel_t, 1, z, 0)
    h.c(z, 0, f2, 1)
    din = h.obj("delay 15", 550, 190)
    h.c(sel_t, 0, din, 0)
    fin = h.msg("1 15", 550, 215)
    h.c(din, 0, fin, 0)
    h.c(fin, 0, gl, 0)
    # deselected: fade out over 15 ms, keep running 20 ms (fading), then stop
    des_t = h.obj("t b b", 750, 140)
    h.c(ss, 1, des_t, 0)
    one = h.msg("1", 800, 165)
    h.c(des_t, 1, one, 0)
    h.c(one, 0, f2, 1)
    fout = h.msg("0 15", 850, 165)
    h.c(des_t, 0, fout, 0)
    h.c(fout, 0, gl, 0)
    h.c(des_t, 0, dout, 0)
    endf = h.obj("t b b", 750, 215)
    h.c(dout, 0, endf, 0)
    zz = h.msg("0", 800, 240)
    h.c(endf, 1, zz, 0)
    h.c(zz, 0, f2, 1)
    h.c(endf, 0, rec, 0)
    h.save(os.path.join(out_dir, "ehost.pd"))
