# Project notes

This is the working memory for this project: read it first in any new session.

## Setup
- **Hardware:** Organelle M (grey), Raspberry Pi CM3 (4× Cortex-A53, 1.2 GHz). Pd audio runs on one core.
- **Software:** Organelle OS 5 with Pd 0.53. Only use objects that exist in 0.53, and **vanilla only** (no externals).
- **Controller:** Lekholm DM48X with firmware 1.20, connected over USB.
  - DM48X settings: Multich 2-13, Poly, Double notes Allow, Breath CC 11 (or Aftertouch).
- **The player:** uses only the DM48X to play. The Organelle keys are function keys, combined with knobs for combos. Music is ambient and experimental.

## Organelle / mother.pd conventions
- **Audio:** send out with `[throw~ outL/outR]`; input with `[r~ inL/inR]`.
- **Controls:**
  - Knobs: `[r knob1..4]` give 0..1.
  - Keys: `[r notesRaw]` gives notes 60..83, velocity 0/100.
  - Buttons: `[r aux]` and `[r fs]`.
  - LED: `[s led]`. Colours: 0 off, 1 red, 2 orange, 3 green, 4 cyan, 5 blue, 6 purple, 7 white.
- **Screen:**
  - Text lines: `[s screenLine1..5]`.
  - Graphics: `[s oscOut]` with `/oled/gFillArea 3 x y w h c`, `gPrintln 3 x y 8 1 text`, `gInvertArea`, `gFlip 3` and `gShowInfoBar 3 0`.
  - Text line N sits at y = 9 + (N-1)·11. The top 8 rows are the info bar.
- **MIDI:**
  - patch_loaded.sh connects the chosen MIDI device to Pd port 1.
  - `[s midiOutGate] 0` stops mother's own MIDI out.
- **Saving:** `saveState` → write to `/tmp/state/` and the OS copies it. DM48 Engine also auto-saves into the patch folder.

## Pd gotchas (all learned the hard way)
- **Values and triggers:**
  - `[v name]` does **not** output when it gets a float. Use `[t b f]` to store the value, then bang.
  - Fan-out order is undefined, so always use `[t ...]`. Trigger outlets fire right to left.
  - For `[pack]`, the hot inlet is the left one: feed it last.
  - A value stored in an `[f]`'s right inlet goes nowhere until the `[f]` is banged. To give an `[expr]` a cold value, wire it straight into the expr's inlet (this bug left MIDI loop notes stuck after an erase).
- **Dynamically created abstractions** (engines) do **not** get `loadbang`. Read shared values with `[r~ eng-...]` or global `[value]`s instead.
- **`[switch~]` starts switched off.** Each mode subpatch needs an explicit `1`.
- **Never put `[s~]` in a subpatch that gets switched off**: it keeps sending its last 64-sample block, which is a loud ~690 Hz tone. Use `[throw~]`/`[catch~]` (a switched-off throw~ adds nothing). This was the tone after clearing the audio loop.
- **Signal objects:**
  - `vcf~`: the lowpass goes silent when cf/q exceeds about sr/2π. Keep q and cf in range.
  - `bob~` at oversample 1 is unstable above about 8 kHz.
  - A `delwrite~`/`vd~` feedback loop can't be shorter than one block (64 samples); use `block~ 16` for short loops.
- **CPU: avoid per-sample `expr~`** in anything that always runs. The FX, the audio looper and Feral use native objects only (`+~ -~ *~ /~ max~ min~ abs~ clip~ wrap~ mtof~`); that cut 8 Feral voices + overdub from 5.8 % to 3.6 % of an x86 core. Overdub "fuzz" on the Organelle was CPU overload (offline renders were clean). The engines' `ex()` formulas are compiled to native objects at build time by `tools/dm48-engine/sigexpr.py` (+ - * /, min, max, abs, fmod(x,1), pow, exp, sqrt, mtof; constants folded; falls back to expr~ otherwise; `NO_SIGEXPR=1` builds the old way). Renders match the expr~ build to 108-177 dB. Glitches when overdubbing with the loop pitched down were CPU (offline clean); the pitch shifter adds ~10 %.
- **CPU, round 2 (per-object costs and a 1/8-rate control block):** measured per object on x86 (64-sample blocks): `*~ +~ -~ /~ min~ line~` ≈ 0.4 ns/sample, `clip~` 0.7, `phasor~ noise~ wrap~ lop~ rpole~` 1.4-1.8, `osc~ cos~ sqrt~` 2, `exp~` 3.6, `vcf~` 5.7, `mtof~` 6.6, `pow~` 8.3. A `[block~ 8 1 0.125]` subpatch's `outlet~ lin` costs 3.9, `outlet~ hold` 1.2 (inlet~ is ~free).
  - Engines compute their costly slow signals in a `pd ctl` subpatch at sr/8 (`Ctl` in `gen_engines.py`): pitch → Hz (with drift/wander), saw rates, Halo's partial `pow~` amplitudes, Volt's and Velvet's cutoffs, Feral's puff detector / wander / vactrol / gate cutoff / VCA. **Only oscillator frequencies may leave through `outlet~ hold` (`c.f()`)**: a held (stepped) amplitude, drive or cutoff crackles when breath moves fast, and it gets recorded into the audio loop (reported on the Organelle as crackly overdubs; offline `t_clicks`-style detection shows it in Velvet). Everything else leaves through `outlet~ lin` (`c.o()`), which costs ~10 `*~`, so cheap formulas stay at full rate and VCA envelopes stay a full-rate `lop~`. Steel stays fully at full rate (nearly all its signals feed the string). One-pole coefficients inside are a^8 and differentiators ×1/8 (same time constants); noise~ into a slow lowpass is ×1/√8. No `r~` inside (block size must match its `s~`). Never feed a ctl output back into the same ctl (DSP loop).
  - `lib/bsaw`: the old naive saw + step cancelled out; removed (4 fewer objects, identical output). Dropping the wrap~ too (u = phase - 0.5) gives the same waveform half a cycle later, but changes how detuned saws line up, so it was kept.
  - Audio looper: each layer is its own `switch~` subpatch, on while its gain target is not 0 (off 100 ms after a fade to 0), out via `outlet~` (a switched-off outlet~ gives zeros). Not throw~/catch~: Pd sorts a catch~ before the throw~s, which delayed the loop by one block. Pitch shifter: the two taps' delay and window are shared by L and R. Output is bit-identical to before, except clear: its fade is now really 20 ms (the old `[$1 60(` turned "0 20" into a 60 ms fade, cut off when the looper DSP stopped at 40 ms).
  - Stress (`t_stress.py`: 8 voices with moving breath, a MIDI loop, an audio overdub pitch-shifted down; x86 % incl. FX 0.94): Under 2.1, Glint 2.4, Lyra 2.4, Hybrid 2.6, String 2.7, Volt 2.7, Feral 2.9, Velvet 3.1, Steel 3.1, Wind 3.1, Doom 3.2, Metal 3.3, Halo 3.3, Frasil 3.8. No clipping; its click detections (at the MIDI loop's chord re-attack and the audio loop seam) are the same, at the same times, in the build before this work.
  - Result (x86, % of one core above the idle FX, 8 voices, best of 3): Feral 2.07 → 1.61, Halo 2.92 → 1.73, Lyra 1.31 → 1.02, Steel 1.89 (unchanged), Under 1.00 → 0.75, Velvet 2.04 → 1.74, Volt 1.49 → 1.40. Audio looper: 1 layer 0.22 → 0.14, 3 layers 0.25 → 0.24, pitch-shifted 0.45 → 0.32, overdub 0.27 → 0.15.
- **CPU, round 3 (overdub crackles on the Organelle, live only - not in the recorded loop - worst with a heavy engine and delay/reverb up):**
  - The delay and the reverb are `fx_switch()`ed subpatches (`sec_rest.py`): off 200 ms after their mix (and throw / freeze) is 0, out via outlet~ (zeros when off). Saves ~0.55 % of an x86 core (~5-7 % of the CM3's). With the effects on the output is bit-identical to before.
  - Tried the reverb at half the sample rate (`switch~ 32 1 0.5`): no saving. A Pd object costs about the same per block at any rate, the reverb is many cheap objects, and the resampling (plus a lop~ whose coefficient clips at half rate) changed the tail. Reverted.
  - `overload()` (`sec_rest.py`): every 20 ms of Pd time, if more than 35 ms of real time passed, Pd was late on the audio clock: toast "Audio overload xN" (at most every 2 s). The way to see on the device when crackles happen.
  - Offline, a 5 ms-resolution CPU timeline (realtime per metro tick in `pd -batch`) of record + two overdubs with Halo and FX up shows no spike tied to the first overdub (its spikes move between runs: this machine's noise). The looper's arrays are `array define`d, which Pd zero-fills at load, so first writes don't page-fault. Why only the first overdub crackled on the device is still open.
- **CPU, round 4 (pops with effects on; "Audio overload" when changing MIDI looper states and clearing):** the overloads came from bursts of control work, not DSP.
  - MIDI looper: stop and clear sent note-offs by scanning `englheld` for every loop channel (17 to 135 × 128 = 15 232 keys, ~1.5 ms on x86, so 15-25 ms on the CM3); REC→PLAY and DUB→PLAY scanned `englive` (2 176 keys). Now `track_on()` (`sec_core.py`) keeps the keys that are on as lines in `[text englheldt]` / `[text englivet]` and the loops visit only those (last line first: a note-off deletes its own line). Measured with `[realtime]` around each action: stop 1.47 → 0.035 ms, clear 1.43 → 0.03 ms, REC→PLAY 0.25 → 0.07 ms, DUB→PLAY 0.24 → 0.035 ms.
  - Audio looper: a layer cut before a full pass is "dirty" and was zeroed with `const 0` on both 45 s sides when it was next taken, i.e. at the start of a recording (3.2 ms on x86). Now dirty layers that are off are zeroed in the background, 4096 samples a millisecond per side ([array get engzero] → [array set] at an onset), starting 100 ms after they become dirty: a whole layer in ~0.5 s. A layer taken before that is still zeroed at once.
  - Reverb, lighter: 2 diffusers (was 4), only lines 0 and 5 modulated (`delread4~` on one `osc~`; the rest fixed `delread~`), one `lop~ 5500` damping a line (was two bands with bass 1.3× longer, so T60 is ×1.15 to keep the tail as long), loop gains at control rate into `*~` right inlets that also carry the Hadamard's 1/√8 (no line~, no output scaling stage; taps ×2.4042). T60 at Size 0.5: 6.9 s (was 6.9), 0.9: 14.3 s (was 14.9). Reverb CPU 0.44 → 0.18 % of an x86 core; delay ~0.05 %.
  - `t_glide.py` now turns delay and reverb off: their tails hold the previous pitch, and with the reverb on the pitch tracker read the mono glide an octave low at one point (the old reverb did it too, with other settings).
- **CPU, round 5 (effects):** delay ≈ 0.10 %, reverb ≈ 0.18 % of an x86 core (both on 0.50 %, both off 0.22 %). Running both in `block~ 128` or `256` subpatches saved nothing measurable on x86 (the reblocking costs what the per-object overhead saves), so they stay at 64.
- **CPU, round 6 (the Amble Lite lessons: measure, gate, nothing piles up):**
  - Measuring: `t_long.py` plays everything for 26 simulated minutes (MIDI loop, 4 live voices with new notes, audio loop, delay, reverb, 6 rotating freeze layers) and times each minute with `[cputime]` (`[realtime]` swings ×3 on a busy machine; each third's quietest minute is the steady estimate). `t_long.py --fast`: 50 notes a second, audio off, the control side of a leak magnified. `t_mpe.py`: the cost of MPE messages (bend + breath every 5 ms on 8 channels), with audio off the steady number. On the device: the ENGINE page shows `cNN pNN`, Pd's `[cputime]` this second and the peak of the last ten.
  - **Never send messages into switched-off DSP.** A switched-off `[vline~]` queues every message and never plays them out. Every voice sent every note to all 14 engines; Glint's strike (`0, 1 4, 0 $1 4` into two `vline~`s) queued 3 segments per note in every voice's switched-off Glint, and each new segment walks the queue: with 50 notes a second the control CPU went 490 → 1410 ms per minute in 6 minutes. Now `ehost` gates the three inputs with a `[spigot]` open while the engine runs for the selection (selected or fading out), and the voice keeps, per input, its last jump and the last two messages after it, tagged with an epoch that moves on at every engine closing (`gen_voice.history`). An engine that opens asks for what came after it closed and gets it replayed: a switched-off `line~` holds exactly the value of its last jump and the target/time of its last message, and Steel's breath attack compares a level with the one before, so renders are bit-identical to before, engine switches under held, bent notes included. A replayed jump goes as `v -1` (no strike). Jumps reach the history on their own inputs (no per-message classification).
  - CPU: the gates save the engines' share of message handling (~0.1 % of an x86 core at 3200 messages a second) and the history costs about as much: neutral. The rest of the ~1 % is every voice filtering every bend and breath (`r eng-bend` / `r eng-breath` → `expr` in all 8 voices).
- **Pd 0.53 by hand** (offline Pd is usually newer; `ci_check.py` section 13): no signal into `lop~`/`hip~`/`bp~` cutoffs (0.54 only: in 0.53 the connection fails silently and the filter sits closed; build a one-pole from `rpole~`, k = 2πf/sr capped at 1); `[expr]` only with long-standing functions (the looper overview's `dbtorms` is written out: `if(x <= 0, 0, exp(0.1151292546 * (min(x, 485) - 100)))`); nothing from `extra`; `vline~` only inside engines (behind ehost's gate).
- **MPE messages, control side** (`t_mpe.py`, and entering the same stream at each stage with audio off; 3200 bends + breaths a second): the arp, even off, ran every message through ~12 objects to pass it on unchanged (0.15 % of an x86 core); the ENGINE page's MIDI monitor made text of every message although it shows 10 a second, on one page (~0.1 %); every voice tested every bend, breath and timbre with an `[expr]` (~0.1 %). Now: arp off = a spigot set when it is switched, straight through; the monitor keeps the last message raw and makes text only when it draws (`eng-mondirty` / `eng-monfmt`); bend / breath / timbre go to the one voice on their channel (`route_voices` in `sec_core.py`, `[array engchmask]`: a bit per voice per channel, kept by each voice from its clone number `$1`) through the clone's 2nd inlet, broadcast only when several voices share a channel or for a layer's master-channel bend. Full path 0.92-1.01 → 0.75-0.83 % (the test's own qlist is ~0.24 % of that). Renders, screens and arp output are identical. What is left is the voice's own work per message (pitch formula, level shaper, engine history) and the qlist.
- **A voice's work per message** (`t_permsg.py`: 20 000 messages in an [until] loop timed with [realtime] inside Pd, the steady way to time control work; ablations showed where it went). Pd's cost is per hop (an object receiving a message), so every change below takes hops out of a message's path, never time or resolution out of what it carries: nothing is thinned, delayed or thresholded. Renders are bit-identical (all engines, engine switches with messages every 2 ms through the fades, one-channel chords, master bends, mono legato, glide with bends, MIDI loop).
  - The engines: the selected one hears its own name (`$1-pitch-$3` ..., the voice's `[send]` retargeted on `eng-esel`), one fading out hears `$1-pitchf` ... through a spigot open while it fades (the voice sends there only while its count of fading engines is above 0). Before, all 14 engines of a voice heard every message, 13 to drop it at a spigot.
  - Level shaper: one `expr` evaluation of where the line~ is (CUR) instead of three; it goes straight into the expr's own start inlet, which works because `expr` evaluates and sends its outputs one at a time, right to left (checked in Pd 0.53's `expr_bang`). No holding `[f]`s, no `[s]/[r]` into it.
  - Bends: a bend the router sent to this voice skips the channel test (it is on that channel); the glide buffer's slot is set at note-on, not tested per bend; with Glide off (length ≤ 5 ms) the glide clock isn't read (the time left is 5 ms anyway); a `[msg $1 $2]` that rebuilt the same list removed.
  - History (engine replay): pitch and timbre keep only the last message after a jump (a line~ needs no more; only Steel's breath attack, on level, needs the one before).
  - The router: the message straight into the `expr` (its first number is the channel), then `[route -1 0]` (nobody / everyone / that voice): 7 hops, was 14. The breath curve (`pow(v/127, curve)`) and timbre's `/127` are computed in the voice's own filter `expr`, which reads the value anyway (no expr, pack and send/receive in `process`).
  - The MIDI looper's recording tap: a spigot set where the loop state is written (all 8 writers of `englstate` go through `[s $0-lsw]`), not an `expr` per message.
  - Fixed: a voice's channel bit was never cleared from the channel it left (its previous channel was read from an `[f]` that was only ever written), so the masks filled up and routing fell back to broadcasting. Checked now (`ci_check` 11c).
  - Result, MIDI in to engine, x86: bend 1.97-2.55 → 1.65-1.74 µs, breath 1.84-2.00 → 1.60-1.64, timbre 1.23-1.31 → 0.98-1.03; from the voices' side: bend ~1.8 → 1.1-1.3, breath ~1.7 → 1.1-1.3, timbre ~1.05 → 0.6-0.75.
- **MIDI looper with long loops (fixed):** `[text get]`, `[text insert]` and `[text delete]` find line n by counting lines from the top (Pd's `text_nthline`), so their cost grows with n. The player read every event twice that way, recording appended with `text insert englp 1e+06` (a count of every line to find the end), a speed change or undo counted or deleted line by line, and every cycle sorted the loop. With an expressive MPE loop (bend + breath every 5 ms on 4 channels, 8 s: ~12 600 events), on a PC: playing cost ~5 s of CPU a minute (forward) and ~8 s (reverse) - more than the whole Organelle - a speed change 0.24-0.35 s, an undo 0.67 s. Now: the player reads with `[text sequence]` (`fetcher()` in `sec_looper.py`: it steps to the next line for that line's cost, and seeks only when the line wanted isn't the next one); reverse reads a reversed copy `englpr` (`sort -r`, made again only when the loop changed and only when playing reverse); recording appends with `[text define]`'s `addline` (the `;` made with `[list tosymbol]` from 59); the loop is sorted at a cycle start only when something was added (`engldirty`); a resync finds its place by binary search over the sorted times; undo rebuilds the loop without the top layer in one pass (`englpu`). Playing: 5 s → 0.34 s a minute (forward), 8.4 → 0.54 s (reverse); speed change 0.24-0.35 s → 1-5 ms; undo 0.67 s → 4 ms. Renders identical (record, overdub, speed changes, reverse, undo, clear, a new take in reverse). Check: `ci_check` 12b. Still a burst: the sort at each cycle start while overdubbing (1-5 ms on a PC for 12 600 events), and making the reversed copy when a long loop is first played reverse (~3 ms).
- **Audio looper and effects:**
  - The writer (input mix, old-sample reads, two `tabwrite~`) is its own subpatch, on from 'start' to 'stop' (`[s $0-awcmd]`): it ran all the time a loop existed. Same samples written (a switch~ turned on with 'start' begins at the same next block).
  - Stopped (high B), the looper's signals are switched off once the level has faded and the writer is done (a layer whose overdub just ended is written to the end of its pass first). Every smoothed signal changed while stopped (an undo's or decay's gain fade, pitch, level, Pre/Post) reports its ramp (`wakes()`, `[s $0-awake]`) and switches them on until it is done, so every ramp runs when it would have; played again, they are switched on first (the playhead is reset anyway). Stopped: +0.13-0.15 % → +0.03-0.07 % of an x86 core. Renders identical to before (record, overdub, stop during an overdub and start, undo while stopped, pitch, speed, reverse, decay, level, clear, a new take).
  - **Fixed, ghost tails:** the delay and the reverb are switched off 200 ms after their mix reaches 0, and a switched-off delay line keeps what it held: turning the mix up again later played that frozen tail (reverb −12 dB below the original tail, after 3.4 s of silence; the delay's old echoes). `fx_switch()` now empties its delay lines when it switches on from off (not when it was still running: a quick dip of the mix keeps its tail, bit-identical).
  - **Fixed, the pitch shifter's old blip:** its delay lines were written only while it ran, so switched on again its taps read the loop as it was when it was switched off (another loop, after a clear) for the first window, or zeros the first time. Its lines are now written whenever the looper runs (outside the switched part, created after it so the order in a block stays read-then-write): the output while it runs is bit-identical, and the first window now matches a shifter that was never switched off (within 0.005; it was 0.10-0.18 off).
- **CPU meter on every screen (for testing):** hold low A and turn any knob (right of centre on, left off; off at load). The arp dot and breath meter's place on the top strip then shows "now peak": Pd's `[cputime]` over the last 100 ms and the highest 100 ms of the last 3 s, % of one core (`cpu_meter()` in `sec_oled.py`; the ENGINE page keeps its per-second `cNN pNN`). Use it on the Organelle to see which actions spike; offline (`pd -batch` runs faster than real time) the numbers mean little.
- **The OLED** (`sec_oled.py`): every draw goes through `[s eng-oled]` (a relay that marks the screen dirty; text lines mark it too). Frames every 60 ms, 120 while the CPU meter reads above 70 % (the OLED's messages are OSC-formatted and sent by mother.pd in the same Pd, and its program runs on the same core: under load messages are lost). Each part of the status strip (tabs, loop bar, arp dot, breath meter) is redrawn only when its state changed; the flip only when something was drawn; the whole strip every 3 s in case something drew over it. Before: ~190 OLED messages a second, always; now ~6 idle, ~55 with breath moving. `ci_check.py` section 14.
- **Freeze** (`freeze()` in `sec_rest.py`) replaced the reverb freeze. A tap captures 0.75 s of dry + delay into one of 7 rotating buffers (`engfz0..6`) and plays it as a granular hold: two 250 ms grains with Hann windows at 50 % overlap (they sum to 1), random start per grain (`samphold~` of `noise~` at the phasor wrap). One grain clock is shared by all layers; each layer is two `tabread~` and a gain in its own `switch~`ed subpatch, and the whole freeze subpatch is switched off once everything has faded. 6 layers: 0.15 % of an x86 core (0.46 % with a clock per layer and `tabread4~`). The 7th tap fades the oldest out over 1.5 s; holding high C 0.7 s fades all out over 2 s.
- **Measuring CPU offline:** child CPU time (`resource.getrusage`) of a 100 s run minus a 10 s run (cancels start-up and the 95 MB looper allocation); wall-clock timing is too noisy.
- **`expr`:**
  - No `wrap()`; use `fmod(x + 4, 1)`.
  - Up to 16 outlets with `;` works. Inside a `.pd` file the `;` must be escaped as `\;`.
- **Text and lists:**
  - `[text define]`: writing an empty text fails. Check `text size` first.
  - A message box receiving a list uses `$1` for the first element.
- **lib/bsaw:** the right inlet takes `eng-sawk / freq` (sample rate / (2.5·f)). Multiplying instead of dividing gives aliased saws. That bug was fixed in Volt and Velvet.

## DM48X tuning format
- A tuning is 48 notes in this order: blow 1-12, draw 1-12, blow+slider 1-12, draw+slider 1-12. In the firmware the table is at 0xAB28.
- Send/Receive tuning: the notes go as plain MIDI notes, recorded or played as a `.mid` file. All files in `tunings/` are format 0, channel 1, with 48 note-on/off pairs.
- The DM48X only stores note numbers. Just intonation and other microtuning are done in the synth (TUNE page scale + Key).
- Included tunings (`make_scales.py`, 54 + Order test) sit in folders (Ambient, Chromatic, Frasil, Richter, World); LIBRARY knob 2 picks the folder (0 = All). Richter Low in all 12 keys (key note G2-F#3, slider +1 octave), Country, Paddy Richter, Harmonic Minor, Chromatic (slider = +1 semitone: Solo C/G, Low C, Augmented, Diminished), Ambient and World scales.
- In DM48 Engine, a tuning whose name ends in a key ("Richter Low D") also sets the TUNE Key when sent.
- While a tuning is being sent, DM48X input is ignored, plus 0.6 s afterwards. This fixed a reported "pop".

## DM48 Engine design (short)
- **Engine contract** (`engines/README.txt`):
  - One voice per file, with inlets pitch, level (breath) and timbre, each taking "value ms" pairs. One `outlet~`.
  - A pitch message with ms 0 means a new note.
  - Knobs are shared as `[r~ eng-p1~..p4~]`.
- **MPE:**
  - The MIDI looper keeps each live channel's last bend (`englbraw`) and writes it at time 0 of every new take or overdub layer, so a bend sent before recording is not lost.
  - Internal channel = 17·layer + MIDI ch.
  - Each voice is keyed by ch·128 + note.
  - Per-voice just intonation reads `engjust[(note-key+120)%12]`.
- **Audio looper** (`sec_aloop.py`):
  - **Layers:** 6 stereo layers, `engaL0..5` / `engaR0..5`, 45 s each (about 95 MB, allocated at load).
  - **Playback:** one `phasor~` playhead reads every layer, and each layer has its own gain (`engag`, used for undo and fade).
  - **Decay:** each pass the other layers' gains are multiplied by `engafb`, gliding over the whole pass; the layer being written decays at the write head (k = `engafb` from its second pass). An overdub layer is silent during its first pass, because the playhead would otherwise read what the slot held before (an older loop) ahead of the writer.
  - **Speed per layer:** each layer stores its own mapping, read index = phase × A + B. A is ±(samples per pass at the recording speed) and B is 0 or the length. Overdubs at any speed or direction therefore follow later speed changes like tape (`$0-alayset j A B`). Layers stopped before a full pass are marked `engadirty` and zeroed when reused.
  - **Writing:** one writer (`tabwrite~` with `set` / `start N`) writes the newest layer as input×gate plus existing×k. k is 0 for the first pass and 1 after that. A layer always gets at least one full pass, so a reused layer never contains old audio.
  - **Wraps:** the playhead phasor runs freely and is reset only when playback (re)starts.
    - A clock (`$0-atick`) fires about 3 ms after each wrap, scheduled from the snapshot phase, so it never drifts.
    - At each tick the writer carries on across the seam: the x samples it wrote past the layer end are copied to the start, then it continues with `start x`.
    - The writer starts at playhead + 1 sample: `snapshot~` holds the last sample of the previous block, and `tabwrite~ start` begins at the next one.
    - The overdub re-reads the old sample with `tabread~` at the rounded index, because `tabread4~` would blend in the neighbour just overwritten.
    - The first take records 12 ms extra and crossfades it into its start, so the seam is click-free.
    - `t_clicks.py` measures clicks (bursts above 8 kHz); `DBG_ALOOP=1` records a sample counter for alignment checks.
  - **Speed and pitch are continuous** (the MIDI loop speed stays in 0.1 steps: it drives the MIDI clock). Speed knob = varispeed: centre 1x, right up to 4x, left slows to 0.05x at a third of the way, then reverse to -1x at full left (|speed| >= 0.05).
  - **Pitch shift:** continuous (not in semitone steps); two crossfaded `vd~` taps in a subpatch that is switched off at 0 semitones; speed and window glide (`line~`).
  - **Tap points:** Pre `eng-tap-pre` / `eng-aret-pre` (into the FX); Post `eng-tap-postL/R` / `eng-aret-L/R` (before the limiter).
  - **DSP:** switched off until the first recording (`$0-adsp`).
- **Screen views** (`scope()` in `sec_oled.py`):
  - High G# cycles the views; the page rows are gated by `$0-rowson`.
  - Waveforms are sent as `sendtyped /oled/gWaveform ib 3 <128 y>`, as the Organelle's own patches do.
  - The scope finds a rising zero crossing in a 1024-sample capture and auto-scales.
  - The loop view draws the per-layer overviews (`engov<j>`) and the playhead.
- **Engines (no morphing):**
  - Every engine in `engines/` is created once at start-up in every voice: `eng-add index engines/NAME` makes an `[ehost]` in `pd $0-eng`.
  - Only the selected engine runs (`eng-esel`). Switching fades the old engine out over 15 ms, then the new one in.
  - Nothing is created while playing. On the Organelle, creating objects while DSP runs (the old dynamic slots and the morph) made Pd rebuild its DSP graph, and that popped.
  - Engines get the argument `eng`, so `[r~ $1-p1~]` means `eng-p1~`.
- **Panic (low D#)** sends `eng-panic`: notes off, both loopers stopped (kept), freeze, wet-only and arp off, and every `delwrite~` in the FX cleared.
- **VOICE page (low F#): legato and glide.**
  - Mono legato bypasses `[poly]`: the `mono` subpatch in `process` keeps a stack of held keys (`engmono`) and sends voice 1 "key -1" for a legato change (velocity < 0 = no new attack, glide to the new key's pitch). Releasing it goes back to the top of the stack.
  - Glide: every note start goes into a 16-entry buffer (`engpbuf` pitch, `engpbuft` time, `engpbufh` held). A new note searches notes started > 30 ms ago and glides from the nearest one (+1 semitone per second of age, so the last chord wins) or the latest one (From last). Glide legato = only held notes. `[poly]` is round-robin, so a per-voice "last pitch" doesn't work for chord glides.
  - The engine gets "source 0" then "pitch ms". A bend during a glide uses the remaining glide time.
  - VOICE values are saved after the engine name in settings.txt (`SAVED_TAIL`), so older settings files still load.
- **Feral** (built from scratch, no shared parts): capacitor-charge osc (ramp blended with a sin quarter by breath²) with poly-BLEP, hard-synced slave (wrap~(phase × ratio)), half-rate square sub, puff detector (rzero~ differentiator → rpole~ hold), vactrol LPG (max~ of breath and a slow rpole~ tail; one-poles with a = 1 − w), asymmetric diode clipper. No expr~ at all: per-sample expr~ is slow, so the first version (25 expr~) cost 2.5× the other engines.
- **Hybrid / Doom** (`gen_hybrid.py`): modes are `switch~` subpatches picked by a control knob (`modes()`: int(v × n)); selecting fades in 10 ms, deselecting fades out and switches off 20 ms later. A mode's `delwrite~`s, and the Strings body's filters, are cleared when it is switched on (`[s $0-on-<mode>]`), else old contents ring out as a click; Strings is fed through a 30 ms ramp so the combs build up. Per-mode level trims (`gains=`) keep all 16 Hybrid combinations within ~2.5 dB. Knob changes made right after an engine switch are overwritten when the engine restores its saved knobs (tests wait ~1 s). Test engine knob positions with `harness.eng_knob(name)` / `ENGINE_NAMES`, never a hard-coded count.
- **Frasil / Glint** (`gen_frasil.py`, after FRASIL, MPL-2.0: reimplemented from its design, no code copied). They keep FRASIL's response to pressure (breath): Frasil's choir cutoff +0.5 x pressure through a one-pole, its partials' tilt; Glint is FRASIL's struck bell, pressure = gain 1 + 1.5 x and a longer ring, its tone unchanged. ("Harder breath adds harmonics" is for the Jaffedrone engines only.) Frasil's three layers are `switched()` subpatches, each with its own Ctl block, so a layer turned down costs nothing; drifts are slow `osc~`s (a Ctl object costs as much as a full-rate one: keep Ctl blocks small - Frasil's first version had 272 objects there and cost 4 %).
- **Wave / Table** (`gen_wave.py`, `gen_table.py`). Wave: pulse (two band-limited saws, the second offset by the width), triangle, lib/bsaw saw, sine + harmonics 2-6 at g^(n-1)/n (g from breath x Width); each shape a switched subpatch. Table: 13 tables x 8 frames x 6 band-limited levels (128 .. 4 harmonics, picked by pitch so the top harmonic stays under ~18 kHz), 1024 points + 3 guards, in a 13-channel wav the host reads into engwt0..12 (one array per table keeps the index under 50000: float precision; [tabread4~]'s onset inlet is a float, so it can't carry the offset). Pack waves are turned to sine phase on the fundamental so frames morph without cancelling. Both have a square sub an octave down (Body). Filters: [vcf~] goes silent once cutoff / Q passes ~7 kHz (cf / q > 1), so Wave keeps Q >= 1 and cutoff <= 6 kHz; Table's SSM-style 4-pole is 2 linear [slop~] (signal cutoff, core since 0.50) + [vcf~ 2.2], flat within ~3 dB to 3 kHz, after a rational tanh drive (Audity-78). x86, 8 voices above FX: Wave 1.5 % (pulse), Table 2.0 %. Levels within ~1.5 dB of Velvet at hard breath.
- **Metal / String / Wind** (`gen_jaffe.py`, ported from Jaffedrone, MIT). No plucks or strikes: breath is the rub, the bow or the mouth, and harder breath adds harmonics (checked: >4th-harmonic energy rises 12-50 dB from soft to hard breath, except the reeds, which brighten ~4 dB and get louder 6 dB). A reed model speaks at one strength above its threshold, so Wind keeps the pressure in the speaking range while there is breath (as Jaffedrone's base pressure does), lets breath open the bore's wall filter, and adds a breath-following level. The double reed needs a DC blocker in its loop (Jaffedrone's has none but its ear correction). Waveguides run in `block~ 16` subpatches (delays down to 0.37 ms).
- **Frasil tunings** (`make_scales.py` `chord_walk`): blow = one chord, draw = a second chord, plain holes the lower octave, slider +12.
- **Steel** has no pluck: breath is the bow. Knob 4 Attack = minimum rise time of the breath level (5 ms – 2 s).
- **Voice allocation:** one voice per key. A repeated note-on first releases the key, and orphan note-offs are dropped (`engkeyon`). This fixed stuck notes after clearing the looper.
- **Loudness:** engines are level-matched within about 1.5 dB (`t_loud.py`).
- **Settings:** defaults are used only when `settings.txt` is missing. The harness resets settings before each test run, because auto-save writes into the patch folder.
- **Knob pickup:** the continuous knobs move relative to their current value (the `REL_CUR` table in `sec_ui.py`). Selector knobs jump.
- **Reverb:** 8-line Hadamard FDN with 2 input diffusers, two modulated lines, one damping low-pass a line, and freeze (see CPU round 4).
- **CPU** (offline x86 benchmark, 8 voices sounding): engines use 0.75-1.9 % of one core above the FX (see CPU round 2). The CM3 is roughly 8-10× slower.

## What we learned from reference patches (ideas only, not code)
| Source | Idea | Status |
|---|---|---|
| VerbRack | 8-line FDN reverb, knob pickup modes, auto-save | done |
| SuperSynth | each oscillator shape in its own `switch~` subpatch | used in Hybrid and Doom |
| vcs.cc (CC BY-NC-SA) | pitch-dependent caps on folding and drive (anti-alias), STK reed, sr/8 control block, CZ phase distortion | caps done; CZ in Hybrid; sr/8 control block in all engines |
| KnightSky | soft limiter inside the feedback loop, re-pitched freeze, exciter, OLED dirty-row redraw | ideas |
| Big Bottom (WTFPL) | wavetable band-limited saws, shared modulation bus, drift | ideas |
| Wave Folds | `pd~` for multi-core voices, crossfaded mode switches | ideas |
| DOOM_SYNTH (BSD + Commons Clause) | breath-ducked dirty parallel chains, rational tanh, pitched noise grit, spring reverb | done: Doom engine |
| Elements / Rings / Braids / Clouds (MI ports, externals) | modal tuning f·n·(1+g·n²), sympathetic strings, vowel formants, Clouds-lite granular | modal, strings, vowel in Hybrid; Clouds-lite on the roadmap |
| Juno-104, NESWave, DUST, Mellotron, PLAY | delayed vibrato, PWM sub, tape wow, breath-gated tape | ideas |

## Roadmap
1. **Hybrid** and **Doom** engines: done (`gen_hybrid.py`).
2. **Ideas to evaluate:**
   - Clouds-lite granular master stage, breath-driven.
   - A sympathetic-strings bus.
   - OLED dirty-row redraw.
3. **Test on the real hardware:** MIDI out, clock, CPU and the speaker pop.
