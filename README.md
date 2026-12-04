# Organelle development

Pure Data patches for the **Critter & Guitari Organelle M** (Raspberry Pi CM3, Organelle OS 5, Pd 0.53),
built for the **Lekholm DM48X** MIDI harmonica (MPE + breath).

**Latest release:** [v2.2](../../releases/tag/v2.2) · [all releases](../../releases)

## Patches (`patches/`)

Copy a folder into the Organelle's `Patches` folder (USB stick or SD card).

| Patch | What it is |
|---|---|
| **DM48 Engine** | The main project. An 8-voice MPE breath synth host with plug-in engines (Feral, Volt, Halo, Under, Velvet, Steel, Lyra, Hybrid, Doom, Frasil, Glint, Metal, String, Wind, Wave, Table). Includes legato (mono) and polyphonic glide, an MPE MIDI looper (reverse/speed), an audio looper, a breath arpeggiator, delay, an FDN reverb with freeze and a limiter, MIDI echo and clock with tap tempo, 78 scales in 10 families (just intonation, world tunings) and a DM48X tuning librarian. Manual: `docs/DM48 Engine Manual.pdf`. |

## Source (`tools/`)

The patches are **generated** by Python scripts, so they can be rebuilt and tested. The Organelle itself only runs the `.pd` files.

- `tools/dm48-engine/`: generator for DM48 Engine.
  - `./build.sh` rebuilds `patches/DM48 Engine` and the manual.
  - `gen_all.py` assembles the patch; `gen_engines.py` holds the engines and `engines/README.txt` (the engine contract); `sec_*.py` are the host sections (MIDI, keys, looper, UI, library, audio FX, MIDI out, arpeggiator, OLED); `make_scales.py` and `astral_scales.json` hold the scale data.
  - Tests: `t_*.py` with `harness.py`, which runs the patch offline in Pd with timed events and records audio. `tload.sh` is a quick load check.
  - `gen_hybrid.py` holds the engines with mode knobs (Hybrid, Doom); `gen_frasil.py` Frasil and Glint (after FRASIL); `gen_jaffe.py` Metal, String and Wind (after Jaffedrone); `gen_wave.py` Wave; `gen_table.py` Table (its single-cycle sources in `waves/`).

Requirements for building and testing: Python 3, numpy, Pure Data 0.53+ (`pd -batch`), and Chromium for the manual PDF.

## Releases

Ready-to-install zips are on the **Releases** page. They are built by `.github/workflows/build.yml`, which
also runs on every push and pull request.

To make a release, set the new version in `VERSION` and in the README's **Latest release** line (CI checks
the two match), put what is new at the top of `.github/release-notes.md`, then push a tag:

```
git tag v2.3
git push origin v2.3
```

Running **Actions › build › Run workflow** with `release_tag` filled in, or creating a release on GitHub's
Releases page, does the same. The workflow then:

1. Rebuilds DM48 Engine and its manual from `tools/`.
2. Fails if the committed `patches/` folder doesn't match the source.
3. Runs `ci_check.py`, which plays the patch offline in Pure Data and checks engines, engine switching, both loopers, undo and the tuning library.
4. Publishes the zip and the manual as a full GitHub Release marked **Latest**. Its notes are
   `.github/release-notes.md`, followed by GitHub's list of the pull requests merged since the last release.

A tag typed as `V2.3` or `2.3` is published as `v2.3`; running again for the same tag replaces the files.
Without a tag, the run keeps the zip as a workflow artifact.

To build locally: `tools/dm48-engine/build.sh`, then `tools/package.sh v2.3`. The zip goes to `dist/`.

## Notes

See **[NOTES.md](NOTES.md)** for design decisions, Pd and Organelle gotchas, the DM48X tuning format, what we learned from reference patches, and the roadmap.

## Credits

- Scale data adapted from the **Astral** patch's scale library.
- **Steel** is after *Steelie* by gur_shulman (WTFPL).
- **Lyra** is after *LIRA-8* by Miguel Moreno (BSD).
- The reverb design follows *VerbRack* (an 8-line FDN). It is a reimplementation; no code was copied.
- **Frasil** and **Glint** are after [FRASIL](https://github.com/styvesgoupil/frasil) by Styves Goupil (MPL-2.0): reimplemented in Pd from its design, no code copied.
- **Table**'s filter follows the SSM2040-style model (4-pole cascade, tanh drive) of [Audity-78](https://github.com/Luminous-Works/mpc-vst-audity-78) (MIT). Its eight Wiard tables are banks of the Wiard-designed Blacet Miniwave ROMs (`morph.256`, `bosch.256`) from [stretta/miniwave-roms](https://github.com/stretta/miniwave-roms), which states no licence. Its Saws, Warm, Hollow, Metallic, Gritty and Bass tables are single-cycle waves from EZBOT's Single Cycle Waveforms pack (modbang.com).
- **Metal**, **String** and **Wind** are ported from [Jaffedrone](https://github.com/mercurious/jaffedrone) by mercurious and sydilaxe (MIT).
- Other reference patches were studied for ideas only, and none of their files are included.
