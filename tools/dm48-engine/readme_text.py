README = """DM48 ENGINE  -  breath synth host, MIDI looper and DM48X tuning library
for the Critter & Guitari Organelle (OS 5)  -  made for the Lekholm DM48X
(Full manual: DM48 Engine Manual.pdf)

SETUP
 1. Copy the "DM48 Engine" folder into Patches (USB drive / SD card / web editor).
 2. Plug the DM48X into USB. System > MIDI Setup > Device: DM48X > Save.
 3. DM48X: MIDI channel = Multich. 2-13, Mono/poly = Poly, Double notes = Allow,
    Breath CC# = 11 (default) or Aftertouch. Breath sens must not be Off.
 4. Load DM48 Engine. (Plugged in later? Reload the patch.)

KEYS  (the Organelle keyboard is a control surface; play the DM48X)
 Low octave:  C PLAY  C# LIBRARY  D SHAPE  D# panic  E FX  F SETUP  F# VOICE  G TUNE  G# ARP (again: ARP-BR)  A ENGINE
              A# loop undo   B loop stop/start
 High octave: C freeze (tap = add a layer, up to 6; hold = off)  C# delay throw (hold)  D octave down  D# octave up  E wet only
              F tap tempo  F# arpeggiator  G arp permutations
              G# screen view (pages > scope > loop waveform)
              A audio loop rec/play/dub (hold 1 s = clear)  A# audio undo  B audio stop/start
 D# PANIC: notes off, loops stop (kept), freeze/throw/arp off, delay and reverb emptied.
 Keys act when released. Hold a key and turn a knob for a combo:
   low C + knob  PLAY2: 4 more engine parameters (knobs 1-2 the engine's own, 3 Drift, 4 Bend);
              release low C to go back. Defaults = the engine's normal sound.
   B + knob   loop speed: centre normal, left = reverse (faster further left),
              right = forward (faster further right). MIDI clock follows.
   C + knob   reverb size      C# + knob  throw feedback     E + knob  reverb amount
   F + knob   tempo 40-200     F# + knob   the ARP page knobs
   high A + knob 1 audio loop varispeed (left: slower, then reverse; right: faster), 2 pitch (continuous, -12..+12), 3 level, 4 loop decay (left off, right fast)
   high B + knob  audio loop records Pre / Post effects
   Audio overdubs keep the speed they were recorded at (tape style): dub at 2x, play at 1x = an octave down.

AUX / FOOTSWITCH = LOOPER
 tap: record > play > overdub > play ...   hold (0.7 s): clear.  On LIBRARY, Aux sends.

PAGES (knobs 1-4)
 PLAY    the engine's four knobs           SHAPE   Breath>Tone, Body, Release, Breath Curve
 FX      Delay, Feedback, Delay Mix, Reverb (limiter always on)
 SETUP   Octave, Note Bend, Ch1 Bend, Vibrato rate (CC 1 = vibrato depth)
 TUNE    Family, Scale (78 scales in 10 families: Western, Temperament, Gamelan, African,
         Japanese, Chinese, SE-Asian, Maqam, Indian, Byzantine), Key. Scales retune each note.
 ENGINE  Engine, MIDI MPE/Standard, Level, MIDI out (Off / Echo / Echo+Clock); line 4 = MIDI in
 VOICE   Poly / Mono legato, Glide 0-2 s, Glide always / legato only, From nearest (poly glide) / last
 ARP     Rate 1/2-1/32, Pattern (up, down, up-down, pedal, random), Octaves 1-4,
         Gate 5-100 % (then the note fades at the Release rate)
 ARP-BR  How much breath drives: Volume, Density, Spread, Ratchet (0-100 each, any mix)
 LIBRARY Knob 2 picks a folder (All, 1 Richter, 2 Richter Alt, 3 Irish, 4 New Age, 5 Ambient, 6 Chromatic, 7 World, 8 Experimental, 9 Dissonant), knob 1 a tuning, Aux sends it (DM48X: Tuning editor > Receive tuning)

SCREEN
 Top strip: [page tabs] [loop bar] [arp dot] [breath meter]
 Rows 1-4 (PLAY style): knob number, value bar, name and value. Line 5: page + looper.

ENGINES (engines/ folder; add your own - see engines/README.txt)
 All engines load at start-up; switching while playing is a quick, pop-free fade (held notes carry over).
 feral  raw/unstable/weird Sync Snarl Tone Tail
 volt   raw/electric      Fold Grit Detune Tone
 halo   ethereal/resonant Shimmer Resonance Air Bloom
 under  bass/subharmonic  Subs Drive Tone Octave
 velvet lush VA pad       Cutoff Spread Swell Warmth
 steel  pedal steel string Tone Sustain Steel Attack
 lyra   LIRA-8 drone voice Mod Sharp Detune Drive
 hybrid source x body      Source Body Color Shape
        Source: Phase Vowel Pulse Breath / Body: Filter Modal Strings Tube (knob quarters)
 doom   drone + dirt chain Chain Mod Dirt Tone
        Chain: Rip Tear Metal Flesh (knob quarters); breath pushes clean -> dirty
 frasil ambient drone       Layers Souffle Motion Timbre   (after FRASIL by Styves Goupil)
 glint  FM bells            Ratio Bright Decay Ring         (after FRASIL's GLINT; breath = louder, longer)
 metal  sung metal bodies   Body Bloom Shimmer Tone         (after Jaffedrone; Body: 8 bodies in eighths)
 string bowed string        Bright Buzz Stiff Sustain       (after Jaffedrone; jawari buzz)
 wind   reeds               Reed Bright Air Vibrato         (after Jaffedrone; Reed: single, double, free)

Steel is after Steelie by gur_shulman (WTFPL); Lyra is after LIRA-8 by Miguel Moreno (BSD licence).

While a tuning is sent, MIDI from the DM48X is ignored (until 0.6 s after), so its replies can't sound.\nScale data: the Astral patch (76 scales, normalised to C).
Saving: automatic, 2 s after a change (settings.txt + engines.txt in the patch folder). System > Save Patch also works.
Knobs: smooth settings pick up from their current value (no jumps when you change page).
Sending a tuning whose name ends in a key (e.g. 'Richter Low D') also sets the TUNE Key.
Reverb: 8-line feedback delay network (after VerbRack), size = decay time.
Freeze: each tap captures 0.75 s of the sound (dry + delay) and holds it as an endless granular layer
(two 250 ms grains from random places, Hann windows). Up to 6 layers; the 7th fades out the oldest.
The layers go to the output and into the reverb. They cost nothing while no layer plays.
"""
