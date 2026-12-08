"""Write DM48X tunings as .mid files: 48 notes in the order
blow holes 1-12, draw 1-12, blow+slider 1-12, draw+slider 1-12 (the firmware's table layout)."""
import math, os, struct, sys
OUT = sys.argv[1]
NAMES = "C Db D Eb E F Gb G Ab A Bb B".split()
def nn(n): return f"{NAMES[n % 12]}{n // 12 - 1}"
def vlq(n):
    out = [n & 127]; n >>= 7
    while n: out.insert(0, (n & 127) | 128); n >>= 7
    return bytes(out)
def write_mid(path, rows, title):
    notes = [n for r in rows for n in r]
    assert len(notes) == 48 and all(0 <= n <= 127 for n in notes), title
    ev = vlq(0) + b"\xff\x03" + vlq(len(title)) + title.encode()
    for n in notes:
        ev += vlq(0 if ev.endswith(title.encode()) else 60) + bytes([0x90, n, 100])
        ev += vlq(60) + bytes([0x80, n, 0])
    ev += vlq(0) + b"\xff\x2f\x00"
    data = b"MThd" + struct.pack(">IHHH", 6, 0, 1, 480) + b"MTrk" + struct.pack(">I", len(ev)) + ev
    open(path, "wb").write(data)
def up(row, k): return [n + k for n in row]
def scale_run(start, steps, n=12):
    out, i, x = [], 0, start
    while len(out) < n:
        out.append(x); x += steps[i % len(steps)]; i += 1
    return out

T = {}
# Folders are numbered so the LIBRARY page lists them in playing order (knob 2): harp tunings first, then
# chordal / new-age and jazz, then melodic experiments, and the dissonant ones last. Two digits: the list is sorted
# as text, so "10" must not come before "2".
F_RICH, F_ALT, F_IRISH, F_NEW, F_JAZZ, F_AMB, F_CHROM, F_WORLD, F_EXP, F_DIS = (
    "01 Richter", "02 Richter Alt", "03 Irish", "04 New Age", "05 Jazz", "06 Ambient", "07 Chromatic", "08 World",
    "09 Experimental", "10 Dissonant")
# --- diatonic (Richter-style) harps: the 10 classic holes plus an extra low hole 1 and high hole 12; slider = +1 octave
RB = [-5, 0, 4, 7, 12, 16, 19, 24, 28, 31, 36, 40]      # blow, relative to the key
RD = [-3, 2, 7, 11, 14, 17, 21, 23, 26, 29, 33, 35]     # draw
def harp(root, blow=RB, draw=RD, bmod=None, dmod=None):
    b = [root + i for i in blow]; d = [root + i for i in draw]
    for h, k in (bmod or {}).items(): b[h] += k          # h = classic hole number (index 1..10; 11 = the extra top hole)
    for h, k in (dmod or {}).items(): d[h] += k
    return [b, d, up(b, 12), up(d, 12)]
KEYS = {"G": 43, "Ab": 44, "A": 45, "Bb": 46, "B": 47, "C": 48, "Db": 49, "D": 50, "Eb": 51, "E": 52, "F": 53, "F#": 54}
ALT_KEYS = ("G", "A", "C", "D", "E", "F")
for key in KEYS:   # all 12 keys, key note between G2 and F#3
    T[f"{F_RICH}/Richter Low {key}"] = harp(KEYS[key])
# Country: draw 5 a semitone up (major 7th in 2nd position)
for key in ALT_KEYS:
    T[f"{F_ALT}/Country {key}"] = harp(KEYS[key], dmod={5: 1})
# Harmonic minor (1st position): minor blow chord, draw with flat 6
HB = [-5, 0, 3, 7, 12, 15, 19, 24, 27, 31, 36, 39]
HD = [-4, 2, 7, 11, 14, 17, 20, 23, 26, 29, 32, 35]
for key in ALT_KEYS:
    T[f"{F_ALT}/Harmonic Minor {key}"] = harp(KEYS[key], HB, HD)
# Natural minor and Melody Maker are played in 2nd position: named after the key you play in (the harp sits a 4th
# above it, so blow hole 1 is the key note)
for key in ALT_KEYS:
    T[f"{F_ALT}/Natural Minor {key}"] = harp(KEYS[key] + 5, bmod={2: -1, 5: -1, 8: -1, 11: -1}, dmod={3: -1, 7: -1, 11: -1})
    T[f"{F_ALT}/Melody Maker {key}"] = harp(KEYS[key] + 5, bmod={3: 2}, dmod={5: 1, 9: 1})
# Spiral: the scale in thirds, blow C E G Bb D F A C ..., draw a scale step above (D F A C E G Bb ...): Mixolydian,
# every three adjacent holes a chord. Diminished: blow C Eb Gb A, draw D F Ab B (two diminished 7ths, all 8 notes of
# the whole-half scale). Both from the extra low hole up (12 holes), slider +1 octave.
SPB = [-5, -2, 0, 4, 7, 10, 14, 17, 21, 24, 28, 31]     # G Bb | C E G Bb D F A C E G
SPD = [-3, 0, 2, 5, 9, 12, 16, 19, 22, 26, 29, 33]      # A C | D F A C E G Bb D F A
DMB = [-6, -3, 0, 3, 6, 9, 12, 15, 18, 21, 24, 27]
DMD = [-4, -1, 2, 5, 8, 11, 14, 17, 20, 23, 26, 29]
# PowerBender (Brendan Power): blow C E G C D F A C E A, draw D G B D E G B D G C - draw bends in place of
# overblows; plus the extra low hole (G / A) and an extra top hole (E / D)
PBB = [-5, 0, 4, 7, 12, 14, 17, 21, 24, 28, 33, 40]
PBD = [-3, 2, 7, 11, 14, 16, 19, 23, 26, 31, 36, 38]
for key in ALT_KEYS:
    T[f"{F_ALT}/PowerBender {key}"] = harp(KEYS[key], PBB, PBD)
# PowerDraw (Brendan Power): holes 1-10 blow C E G C E G A C E A, draw D G B D F A B D G C (Richter low, draw-scale
# top). Its low-octave holes 2* 3* (E / G, G / B) come first; 1* (C / D) has no room in 12 holes
PDB = [-8, -5, 0, 4, 7, 12, 16, 19, 21, 24, 28, 33]
PDD = [-5, -1, 2, 7, 11, 14, 17, 21, 23, 26, 31, 36]
for key in ALT_KEYS:
    T[f"{F_ALT}/PowerDraw {key}"] = harp(KEYS[key], PDB, PDD)
for key in ALT_KEYS:
    T[f"{F_ALT}/Spiral {key}"] = harp(KEYS[key], SPB, SPD)
    T[f"{F_ALT}/Diminished {key}"] = harp(KEYS[key], DMB, DMD)

# --- Irish: Paddy Richter (blow 3 a whole step up: fiddle tunes, the full scale in the low octave), and session modes.
for key in ("G", "A", "Bb", "C", "D", "E"):
    T[f"{F_IRISH}/Paddy Richter {key}"] = harp(KEYS[key], bmod={3: 2})
def session(tonic, steps):
    """The mode step by step: blow, draw, next hole's blow ..., from the 5th below the tonic (24 notes, ~3.5 octaves).
    Slider = +1 semitone: the accidentals and cuts (C natural / C# in D, G# in A ...)."""
    def deg(d):
        o, i = divmod(d, len(steps))
        return tonic + 12 * o + sum(steps[:i])
    n = [deg(d) for d in range(-3, 21)]
    b, d = n[0::2], n[1::2]
    return [b, d, up(b, 1), up(d, 1)]
ION, MIX, DOR, AEO = [2, 2, 1, 2, 2, 2, 1], [2, 2, 1, 2, 2, 1, 2], [2, 1, 2, 2, 2, 1, 2], [2, 1, 2, 2, 1, 2, 2]
for nm, key, steps in (("Major", "D", ION), ("Major", "G", ION), ("Mixolydian", "D", MIX), ("Mixolydian", "A", MIX),
                       ("Dorian", "E", DOR), ("Dorian", "A", DOR), ("Minor", "B", AEO)):
    T[f"{F_IRISH}/{nm} {key}"] = session(KEYS[key], steps)

# --- New Age: four chords per tuning. Blow walks one chord, draw a second; with the slider, blow and draw play a third
# and a fourth chord (not an octave jump), so the button changes the harmony. Any adjacent holes on one row form the
# chord; the plain holes are the lower octave. The name ends in the key (sets the TUNE Key: pick Just for pure chords).
def chord_walk(root, blow_pcs, draw_pcs, sblow_pcs=None, sdraw_pcs=None):
    """blow: 12 notes up from root on the pitch classes blow_pcs (relative to root); draw: 12 notes up on draw_pcs,
    from the first one above root, so hole by hole each draw note sits just above its blow note. Slider: the chords
    sblow_pcs / sdraw_pcs laid out the same way, or (if not given) +1 octave"""
    def run(start, pcs):
        out, n = [], start
        while len(out) < 12:
            if (n - root) % 12 in pcs:
                out.append(n)
            n += 1
        return out
    b = run(root, blow_pcs)
    d = run(root + 1, draw_pcs)
    sb = run(root, sblow_pcs) if sblow_pcs else up(b, 12)
    sd = run(root + 1, sdraw_pcs) if sdraw_pcs else up(d, 12)
    return [b, d, sb, sd]
NA = {   # name: (root, blow, draw, slider blow, slider draw) - pitch classes relative to the root
    "Aurora C":      (48, {0, 4, 7, 11}, {5, 9, 0, 4}, {9, 0, 4, 7}, {7, 11, 2, 9}),   # Cmaj7  Fmaj7  Am7  Gadd9
    "Lydian Dream D": (50, {0, 4, 7, 11}, {2, 6, 9, 11}, {9, 0, 4, 7}, {4, 7, 11, 2}), # Dmaj7  E6  Bm7  F#m7
    "Dorian Mist D": (50, {0, 3, 7, 10}, {5, 9, 0, 2}, {3, 7, 10, 2}, {2, 5, 9, 0}),   # Dm7  G6  Fmaj7  Em7
    "Nocturne A":    (45, {0, 3, 7, 10}, {8, 0, 3, 7}, {5, 8, 0, 3}, {7, 0, 2, 5}),    # Am7  Fmaj7  Dm7  E7sus4
    "Morning F":     (41, {0, 2, 4, 7}, {5, 9, 0, 4}, {7, 0, 2, 5}, {9, 0, 4, 7}),     # Fadd9  Bbmaj7  C7sus4  Dm7
    "Celestial E":   (40, {0, 4, 7, 11}, {2, 6, 9, 0}, {9, 0, 4, 7}, {7, 9, 0, 2}),    # Emaj7  F#7  C#m7  Bsus2/4
    "Sea Glass B":   (47, {0, 2, 3, 7}, {8, 0, 3, 7}, {3, 7, 10, 2}, {10, 0, 5, 7}),   # Bm(add9)  Gmaj7  Dmaj7  Asus2
    "Golden Hour Bb": (46, {0, 4, 7, 9}, {10, 2, 5, 9}, {9, 0, 4, 7}, {7, 0, 2, 5}),   # Bb6  Abmaj7  Gm7  F7sus4
    "Starfield Eb":  (39, {0, 4, 7, 11}, {5, 9, 0, 4}, {9, 0, 4, 7}, {7, 0, 2, 5}),    # Ebmaj7  Abmaj7  Cm7  Bb7sus4
    "Open Sky G":    (43, {0, 2, 7, 9}, {9, 0, 4, 7}, {7, 9, 2, 4}, {2, 7, 9, 0}),     # Gadd9(no 3)  Em7  D6sus2  A7sus4: pentatonic
    "Hymn C":        (36, {0, 4, 7}, {5, 9, 0}, {9, 0, 4}, {7, 11, 2}),                # C  F  Am  G: plain triads, I IV vi V
    "Hymn G":        (43, {0, 4, 7}, {5, 9, 0}, {9, 0, 4}, {7, 11, 2}),                # G  C  Em  D
    "Sus Bloom D":   (50, {0, 2, 7, 9}, {5, 7, 0, 2}, {7, 0, 2, 5}, {2, 7, 9, 0}),     # D6/9(no 3)  Gsus2  A7sus4  E7sus4: no thirds
    "Quartal Glow A": (45, {0, 5, 10, 3}, {2, 7, 0, 5}, {7, 0, 5, 10}, {9, 2, 7, 0}), # stacked 4ths on A, B, E, F#: A Dorian
    "In-sen E":      (40, {0, 5, 7, 10}, {0, 1, 7, 10}, {0, 1, 5, 10}, {0, 1, 5, 7}), # Japanese In scale, each chord leaving one note out
}
for nm, (root, *chords) in NA.items():
    T[f"{F_NEW}/{nm}"] = chord_walk(root, *chords)
# --- Jazz: four-chord progressions as pianists voice them (rootless and quartal voicings, 9ths and 13ths): blow,
# draw, slider blow, slider draw = the progression's four chords; three or four adjacent holes = the voicing.
JZ = {   # name: (root, chord 1 .. 4) - pitch classes relative to the root
    "ii-V-I C":       (48, {5, 9, 0, 4}, {5, 9, 11, 4}, {4, 7, 11, 2}, {1, 4, 7, 10}),  # Dm9  G13  Cmaj9 (rootless)  A7b9
    "ii-V-I Bb":      (46, {5, 9, 0, 4}, {5, 9, 11, 4}, {4, 7, 11, 2}, {1, 4, 7, 10}),  # Cm9  F13  Bbmaj9  G7b9
    "Minor ii-V-i A": (45, {2, 5, 8, 0}, {11, 2, 5, 8}, {0, 3, 7, 9}, {3, 7, 10, 2}),   # Bm7b5  E7b9  Am6  Am9
    "So What D":      (50, {2, 7, 0, 5}, {4, 9, 2, 7}, {3, 8, 1, 6}, {5, 10, 3, 8}),    # quartal 'So What' voicings, D then Eb Dorian
    "Rhythm Bb":      (46, {0, 4, 7, 9}, {9, 1, 4, 7}, {2, 5, 9, 0}, {7, 11, 2, 5}),    # Bb6  G7  Cm7  F7: I VI ii V
    "Blues F":        (41, {0, 4, 7, 10}, {5, 9, 0, 3}, {7, 11, 2, 5}, {2, 5, 9, 0}),   # F7  Bb7  C7  Gm7
    "Giant Steps B":  (47, {0, 4, 7, 11}, {3, 7, 10, 1}, {8, 0, 3, 7}, {11, 3, 6, 9}),  # Bmaj7  D7  Gmaj7  Bb7 (Coltrane)
}
for nm, (root, *chords) in JZ.items():
    T[f"{F_JAZZ}/{nm}"] = chord_walk(root, *chords)
# the Frasil drone tunings (after FRASIL's chords-in-a-key idea): two chords, slider +1 octave
T[f"{F_NEW}/Glacier C"] = chord_walk(36, {0, 4, 7, 11}, {2, 5, 9})          # Cmaj7 / Dm: Ionian, bright and still
T[f"{F_NEW}/Lydian Haze D"] = chord_walk(38, {0, 4, 7, 11}, {2, 6, 9})      # Dmaj7 / E: Lydian's raised 4th, floating
T[f"{F_NEW}/Dusk A"] = chord_walk(45, {0, 3, 7, 10}, {2, 5, 9})             # Am7 / Bm: Dorian, warm minor
T[f"{F_NEW}/Aeolian Tide F"] = chord_walk(41, {0, 3, 7, 10}, {2, 5, 10})    # Fm7 / Eb: Aeolian, dark and calm
T[f"{F_NEW}/Snow Pentatonic G"] = chord_walk(43, {0, 4, 7, 9}, {2, 7, 9})   # G6 / A-D-E: major pentatonic, no clashes
T[f"{F_NEW}/Open Fifths E"] = chord_walk(40, {0, 7, 2, 9}, {5, 10, 3})      # E-B-F#-C# fifths / A-D-G fourths
T[f"{F_NEW}/Mixolydian Eb"] = chord_walk(39, {0, 4, 7, 9}, {10, 2, 5})      # Eb6 / Db: the soft bVII
hd = lambda h: 26 + round(12 * math.log2(h))                                # harmonics of D1 (draw: the odd ones)
T[f"{F_NEW}/Harmonics D"] = [[hd(h) for h in range(2, 14)], [hd(h) for h in range(3, 27, 2)],
                             [hd(h) + 12 for h in range(2, 14)], [hd(h) + 12 for h in range(3, 27, 2)]]

# --- Ambient: open, chordal layouts
qb = [36 + 5 * i for i in range(12)]
T[f"{F_AMB}/Quartal Ladder"] = [qb, up(qb, 2), up(qb, 7), up(qb, 9)]
lb = scale_run(48, [2, 2, 2, 1, 2, 2, 1])
ld = scale_run(52, [2, 1, 2, 2, 1, 2, 2])          # same Lydian, two scale steps up
T[f"{F_AMB}/Lydian Clusters"] = [lb, ld, up(lb, 12), up(ld, 12)]
fb = scale_run(36, [2, 2, 3, 2, 3])                # C major pentatonic from C2 ...
fd = up(fb, 7)                                     # ... and each draw a fifth above its blow: open fifths
T[f"{F_AMB}/Open Fifths"] = [fb, fd, up(fb, 12), up(fd, 12)]
tb = scale_run(50, [3, 4, 3, 4, 3, 4, 3])          # D Dorian in thirds: three adjacent holes = a 7th chord
td = scale_run(52, [3, 4, 3, 3, 4, 3, 4])          # the same, one scale step up
T[f"{F_AMB}/Dorian Thirds"] = [tb, td, up(tb, -12), up(td, -12)]
pb = scale_run(48, [2, 2, 3, 2, 3])                # C major pentatonic
pd = scale_run(57, [3, 2, 2, 3, 2])                # A minor pentatonic (same notes, offset)
T[f"{F_AMB}/Pentatonic Rain"] = [pb, pd, up(pb, 12), up(pd, 12)]

# --- chromatic layouts: the slider raises a semitone, like a chromatic harmonica, so all 12 notes are playable
def chrom(blow, draw):
    return [blow, draw, up(blow, 1), up(draw, 1)]
def solo(root):   # solo tuning: blow C E G C, draw D F A B, three octaves
    return chrom([root + 12 * o + i for o in range(3) for i in (0, 4, 7, 12)],
                 [root + 12 * o + i for o in range(3) for i in (2, 5, 9, 11)])
T[f"{F_CHROM}/Solo C"] = solo(48)
T[f"{F_CHROM}/Solo G"] = solo(43)
T[f"{F_CHROM}/Low C"] = solo(36)

# --- world scales: blow and draw walk the scale (draw one step above blow); slider = +1 octave.
# The name ends in the key, so sending also sets the synth's Key: pick the matching scale on the TUNE page for the true pitches.
def walk(root, steps):
    b = scale_run(root, steps)
    d = scale_run(root + steps[0], steps[1:] + steps[:1])
    return [b, d, up(b, 12), up(d, 12)]
T[f"{F_WORLD}/Hijaz D"] = walk(50, [1, 3, 1, 2, 1, 2, 2])
T[f"{F_WORLD}/Raga Bhairav C"] = walk(48, [1, 3, 1, 2, 1, 3, 1])
T[f"{F_WORLD}/Hungarian Minor A"] = walk(45, [2, 1, 3, 1, 1, 3, 1])
T[f"{F_WORLD}/Hirajoshi E"] = walk(40, [2, 1, 4, 1, 4])
T[f"{F_WORLD}/Pelog C"] = walk(48, [1, 2, 4, 1, 4])
T[f"{F_WORLD}/Slendro C"] = walk(48, [2, 3, 2, 2, 3])
T[f"{F_WORLD}/Double Harmonic E"] = walk(40, [1, 3, 1, 2, 1, 3, 1])

# --- Experimental: symmetric and harmonic-series layouts that still make melodies and chords
harm = lambda h: 24 + round(12 * math.log2(h))   # harmonics of C1
ob = [harm(h) for h in range(2, 14)]
od = [harm(h) for h in range(3, 27, 2)]
T[f"{F_EXP}/Overtones"] = [ob, od, up(ob, 12), up(od, 12)]
und = lambda h: 96 - round(12 * math.log2(h))    # undertones of C7: the overtone series upside down (minor)
ub = sorted(und(h) for h in range(2, 14))
udr = sorted(und(h) for h in range(3, 27, 2))
T[f"{F_EXP}/Undertones"] = [ub, udr, up(ub, -12), up(udr, -12)]
mb = scale_run(48, [2, 2, 2, 3, 1, 2])             # Prometheus / mystic chord on C
md = scale_run(54, [2, 2, 2, 3, 1, 2])             # ... and on F#, a tritone away
T[f"{F_EXP}/Mystic Tritone"] = [mb, md, up(mb, 12), up(md, 12)]
iv = [0, 2, 3, 5, 7, 8, 10, 12, 14, 15, 17, 19]
rb = [62 + i for i in iv]                           # D minor rising left to right
rd = [62 - i for i in iv]                           # its mirror image falling
T[f"{F_EXP}/Mirror"] = [rb, rd, up(rb, 12), up(rd, -12)]
hb = scale_run(48, [1, 3])                         # augmented hexatonic, dreamy and symmetric
hdr = scale_run(52, [3, 1])
T[f"{F_EXP}/Hexatonic Glass"] = [hb, hdr, up(hb, 12), up(hdr, 12)]
m3 = scale_run(48, [2, 1, 1])                      # Messiaen's 3rd mode: three augmented triads interlocked
T[f"{F_EXP}/Messiaen Mode 3"] = [m3, up(m3, 4), up(m3, 12), up(m3, 16)]
T[f"{F_EXP}/Augmented"] = chrom([48 + 4 * i for i in range(12)], [50 + 4 * i for i in range(12)])   # whole-tone pairs
T[f"{F_EXP}/Diminished"] = chrom([48 + 3 * i for i in range(12)], [50 + 3 * i for i in range(12)])  # minor-third stacks

# --- Dissonant: clusters, tritones and jagged leaps, for noise and tension
ib = scale_run(36, [1, 4, 1, 4, 2])                # Iwato on C
idr = scale_run(43, [1, 4, 1, 4, 2])               # Iwato on G
T[f"{F_DIS}/Iwato Void"] = [ib, idr, up(ib, 12), up(idr, 12)]
sc = list(range(48, 60))                           # every semitone; draw a semitone up, slider a tritone away
T[f"{F_DIS}/Semitone Cluster"] = [sc, up(sc, 1), up(sc, 6), up(sc, 7)]
tg = scale_run(36, [6, 1])                         # tritones stacked a semitone apart
T[f"{F_DIS}/Tritone Grid"] = [tg, up(tg, 3), up(tg, 1), up(tg, 4)]
bs = scale_run(36, [11, -8])                       # major sevenths up, minor sixths down
T[f"{F_DIS}/Broken Sevenths"] = [bs, up(bs, 1), up(bs, 6), up(bs, 7)]
ps = scale_run(40, [1, 2, 3, 5])                   # semitone, tone, minor third, fourth ...
T[f"{F_DIS}/Prime Steps"] = [ps, up(ps, 1), up(ps, 6), up(ps, 11)]
lcb = scale_run(47, [1, 2, 2, 1, 2, 2, 2])         # B Locrian, slider a semitone down: cracked and unstable
lcd = scale_run(48, [2, 2, 1, 2, 2, 2, 1])
T[f"{F_DIS}/Locrian Cracks B"] = [lcb, lcd, up(lcb, -1), up(lcd, -1)]

# --- check file: every slot different and easy to read in the Tuning editor
T["Order test"] = [list(range(48, 60)), list(range(60, 72)), list(range(72, 84)), list(range(84, 96))]

os.makedirs(OUT, exist_ok=True)
chart = []
for name, rows in T.items():          # "Folder/Name": the LIBRARY page's knob 2 picks the folder
    path = os.path.join(OUT, name + ".mid")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    write_mid(path, rows, name.split("/")[-1])
    chart.append(f"\n{name.replace('/', ' / ')}\n" + "\n".join(
        f"  {lbl:<14}" + " ".join(f"{nn(n):>4}" for n in r)
        for lbl, r in zip(("blow", "draw", "blow+slider", "draw+slider"), rows)))
open(os.path.join(OUT, "TUNINGS.txt"), "w").write(
    "Tunings in this folder and its subfolders (holes 1-12, left to right; middle C = C4 = MIDI 60)\n" + "\n".join(chart) + "\n")
print("\n".join(chart))
