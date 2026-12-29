# Offline machine handoff

Use a complete, versioned checkout when moving ImageFX to another workstation.
The main TOE needs supporting sources, operators and packages. Keep the target
machine's private shows, media, device settings and motion/MCP configuration
separate from the transfer.

## Prepare locally

1. Identify a reviewed Git commit that contains a clean native build and its
   `docs/native-validation.json`. Keep the source checkout as-is. The full
   commit below is merged **#47**. Its rebuilt main TOE includes **Warm Up
   Entire Show**. The checkout also includes the optional Codex defaults
   example and checker, Smart Auto-Preload, optimized recorded Dance Force,
   Rehearsal Review, Pack Show, handoff verification and Show Transfer Check.
   Unlike #45, this update requires the new TOE. Only this application
   ZIP is needed. If already prepared, [recheck it](#recheck-a-prepared-bundle)
   instead of running preparation again.

   ```console
   python tools/prepare_offline_handoff.py --revision 2aa7d6e5aa6018708a3c85f9d04e71428830222b --target 5090
   ```

2. Keep the four files created under `build/handoffs/5090/2aa7d6e5aa60/`:
   `ImageFX-5090-2aa7d6e5aa60.zip`, `SHA256.txt`, `INSTALL.txt`, and
   `handoff.json`. The target label is only a folder name, not a device address.
   Nothing is transferred, activated, installed, or published.

The tool uses only the pinned committed tree, even if the working checkout has
uncommitted edits. It compares every file in the archive against its Git blob,
applies the credential scan to those bytes, and rechecks all recorded TOE/TOX
artifacts and native source hashes. It refuses machine-local paths, raw audio
and video files, model files, linked entries, transformed exports, and existing
output destinations. Only the published configuration example is allowed under
`.codex/`; do not install it over a working target configuration.

## Recheck a prepared bundle

From the original checkout, or another trusted Git checkout containing that
revision and the prepared bundle under the same `build/handoffs/` path, run:

```console
python tools/prepare_offline_handoff.py --revision 2aa7d6e5aa6018708a3c85f9d04e71428830222b --target 5090 --verify-only
```

For a different bundle, use its own commit and target. New checklists include
the exact recheck command. Run it on the source, not in the extracted ZIP.
It compares the existing ZIP's size and SHA-256 with the sidecars and rechecks
its committed files, credential scan, and TOE/TOX integrity against the pinned
revision. It works on previously prepared bundles without regenerating their
notes. A missing or changed bundle fails the check; nothing is written or
extracted. On Windows use `py -3.11` if `python` is older than 3.11.

To see updated instructions for the tools in an already staged bundle, run
the command with `--print-install` instead of `--verify-only` from the trusted
source Git checkout with the updated handoff script. It runs the same
verification and prints instructions to the terminal without changing
`INSTALL.txt` or any other bundle file. It only shows steps for bundled tools
and features, so an existing archive does not need to be rebuilt for a guide
update. Smart Auto-Preload and Warm Up Entire Show are detected separately.
Each needs both the controls and runtime in the ZIP's verified native build
record. For example, #45 shows Smart Auto-Preload but not Warm Up Entire Show,
even if the source machine now has #47. Use `source_commit` from the bundle's
`handoff.json`, not an older example in the archived README. The Codex
section likewise requires both top-level defaults in the archived public
example and a bundled checker that supports `--check-codex-model`.

## Optional development settings

**Skip this for show playback.** For development, follow the
[project-local Codex instructions](../README.md#optional-codex-defaults-for-imagefx-development)
in the trusted destination checkout. Use only `model` and
`model_reasoning_effort` from `.codex/config.toml.example`. Add or update them
above the first table in the destination's own `.codex/config.toml`. Do not
copy the source machine's private configuration, enable placeholder paths,
or replace the destination's MCP settings.

```powershell
py -3.11 tools/verify_local.py --check-codex-model
```

This checks saved preferences against that checkout's example. It does not
select a model, check account access, or start Codex, MCP or TouchDesigner.

## Check a saved show

The checkout ZIP does not include private show JSON or its media. Before moving
a show, run the **Show Transfer Check** against the JSON written by **Save Show**:

```powershell
py -3.11 tools/check_show_transfer.py ".imagefx/shows/YourShow.json"
```

Use `python3` (3.11+) in place of `py -3.11` on other platforms. TouchDesigner
does not need to be open. The checker reads the saved JSON, not unsaved changes
in the TOE or Look Editor. It does not write files, start workers, or transfer
anything.

- **Error:** An enabled cue or image mask needs a file that is missing, unset,
  invalid, or cannot be checked locally. The report gives the cue number and
  role (cue media, Layer Composite, independent Effects A/B, Dance Force cache,
  or selected Puppet RGBA movie). Links, network shares, and mapped Windows
  network drives are not followed or probed for media; verify those separately.
- **Warning:** A required path exists here but is absolute or leaves its base
  folder. Relink it on the target or reproduce the same folder layout. An
  explicit **File** layer with no file selected also warns: it will be transparent.
- **Verify on the target:** Check the selected GPU and render performance,
  projector routing and displays (including the 2×2 controller, if used), the
  stereo device, and the local camera/CUDA worker for any live-motion cues.
  Playing prepared recorded motion does not need its original dancer footage.

Cue media resolves from the show JSON folder. Relative image-mask paths use the
ImageFX checkout instead; pass `--library-root` if checking against a different
local copy. The terminal report names both folders when masks are referenced.
Run it again using the target's copy of the show after moving media.
Use `--all` for passing, inactive, and authoring-only paths, or `--json` for the
complete report on stdout. Both may contain private paths and cue names; keep
them local. Exit code `0` means no file blockers (warnings may remain), `1` means
there are blockers, and `2` means the show could not be read/parsed or CLI usage
was invalid. A file's presence does not verify decoding or a real venue output.

## Pack a saved show

Use the current checkout's **Pack Show** command to prepare one saved show
without moving the application or contacting another machine:

```powershell
py -3.11 tools/pack_show.py pack ".imagefx/shows/YourShow.json" --name your-show
```

Review the planned files, cue numbers, required/free space and blockers. Add
`--write` to create `.imagefx/show-packs/your-show/` with `preview.show.json`, `media/`,
and `manifest.json`. An existing pack is never replaced. Keep the folder
intact when moving it, and recheck it from a trusted checkout with Pack Show:

```powershell
py -3.11 tools/pack_show.py verify ".imagefx/show-packs/your-show"
```

The copy keeps cue IDs/order, notes, timing, looks and content routing. It
relinks enabled playback dependencies to relative paths, including active
Layer Composite/A/B files, Dance Force caches and the selected Puppet movie.
It leaves out inactive and authoring-only paths, such as the recordings used
to generate motion caches. Keep the original saved show for full editing.
Missing or unsupported playback inputs block creation. Camera workers, stereo
devices and other workstation settings still have to be set up locally.

**Do not load `preview.show.json` into a working calibrated Show Control
session.** It is for off-air review: loading any show applies its saved
mapping, including defaults for missing controls. Pack Show leaves out
source projector calibration and masks. When ready to rehearse at the
destination, save its working calibration to a separate Show Control JSON.
From that machine's trusted Pack Show checkout, run the following using the
destination's own saved show as the calibration source and the folder you
actually copied. First omit `--write` to check what would happen:

```powershell
py -3.11 tools/pack_show.py prepare-target ".imagefx/show-packs/your-show" --projectors-from ".imagefx/shows/TargetCalibration.json" --write
```

This writes a new `target.show.json` next to the preview. It keeps the packed
content routing and uses the destination's projector geometry, overlap, masks,
and other output calibration. If an active target mask is missing, it refuses
to write. Relative masks must be accessible from the extracted checkout, or
relinked in a separate calibration copy. They are not copied into the pack.
The preview, source calibration JSON, and
device settings remain unchanged. Rehearse the target copy with both blackouts
on, audio off, and physical outputs closed before going on air.

Keep the Pack Show folder private. It contains the actual show and media and
must not be committed or added to the offline application ZIP.

## Install later, alongside the current copy

1. Confirm it is safe to use the target machine, stop playback/recording, and
   make a target-local backup of the working checkout, show JSON, mappings and
   referenced media. Retain its display, audio, camera and worker configuration.
   If using Pack Show, save a separate calibration show JSON from the working
   destination checkout before switching to the new copy.
2. Transfer the ZIP and its companion files. Before extraction, compare the
   SHA-256 to the value verified on the source machine and recorded in
   `SHA256.txt`. On Windows, run this in the ZIP's directory:

   ```powershell
   Get-FileHash -LiteralPath '.\ImageFX-5090-2aa7d6e5aa60.zip' -Algorithm SHA256
   ```

   Stop if the hash differs. Extract to a separate folder; do not overwrite
   the working checkout or move the TOE away from its supporting files. The
   ZIP does not include Git history; the destination's hash check needs no Git.
3. Choose the target-local test file from the extracted checkout:

   - With a **private Pack Show folder**, copy it separately from the ZIP,
     verify it, and [create `target.show.json`](#pack-a-saved-show) from the
     destination's saved calibration. Do not load its `preview.show.json`
     into the calibrated session.
   - With an **ordinary saved show JSON**, run the
     [Show Transfer Check](#check-a-saved-show) on its test copy. Keep relative
     paths valid and resolve missing media or mask images before continuing.

4. Open `TD_ImageFX_Library.toe` from the extracted checkout with both blackouts
   enabled, audio off, and physical output windows closed. Point **Show File**
   at the chosen test copy. Do not resave the original show while checking.
5. Run **Pre-Show Check**. Confirm the GPU, cue routing and intended canvas
   size. If you need a cold-start comparison, record a separate first run
   with **Rehearsal Log** before warming any cues. Stop playback and save
   that log before the following pass.

   In builds with [Warm Up Entire Show](show-control.md#warm-up-entire-show),
   keep both blackouts on, audio off and output windows closed. Stop the show
   transport, finish edits, exports and performance samples, and leave the
   TouchDesigner timeline playing. Select **Pre-Show Check → Warm Up Entire
   Show**. **Cancel Warm-Up** keeps partial results; restart the pass for a
   complete report. Under **Open Warm-Up Report**, check actual canvas sizes,
   inspect **SLOW** rows, and resolve **ERROR** rows before repeating. **SKIP**
   includes disabled, nonvisual and live-device cues. This only checks opening
   frames, not audio, live inputs or playback over a full cue.

   After the pass, start a new **Rehearsal Log**. Use **Preload Selected**
   for the first visual and wait for **READY** before GO.

   For [Smart Auto-Preload](show-control.md#smart-auto-preload), choose two
   consecutive visual cues with manual GO and no embedded audio or live camera.
   Keep outputs closed. Check manual playback with Smart Auto-Preload off
   (default). Then turn it on in **Transport** and leave **Adaptive Preload
   Budget** on. Press **Preload Selected** for the first cue, wait for **READY**,
   then press **GO**. After its fade, check **Visual Standby**: the next cue
   should reach **READY** without starting. Press **GO** and repeat the test.
   Compare first-load and warmed transitions in the target's own log. Use
   manual preload for audio, movies with audio enabled and live cameras.
   No show conversion is needed.

   For recorded Dance Force, keep
   the prepared motion JSON with the private test show or Pack Show folder and
   verify its path on the target. Playback does not require the original
   dancer video or another analysis run. With outputs still closed, rehearse a
   crossfade between two force-enabled cues at the target's actual canvas size
   and FPS. Check the motion, glitter, and transition on the target.

   Stop playback and any recording and use **Stop & Save Rehearsal Log**.
   If the extracted checkout includes
   [Rehearsal Review](show-control.md#rehearsal-review), run:

   ```powershell
   py -3.11 tools/review_rehearsal.py --latest
   ```

   Review the log saved on the destination. If it was saved elsewhere,
   replace `--latest` with its quoted local JSON path. Check cue and
   transition performance and keep timeline drops separate from recorder
   drops. A source-machine log is not evidence of target performance. Keep
   logs private; they are not in the application ZIP or show pack.

6. Rehearse the actual outputs, audio and any separate motion workers before
   promoting the new checkout. The archive verifies the source build; it does
   not test the target's TouchDesigner/driver pair, CUDA workers, projectors or
   sound. If something fails, close the new session without saving over the
   original show and reopen the previous TOE from its untouched checkout.

This is a workstation handoff, not the effect package release workflow. Use
`tools/package_release.py` for installer/feed release candidates.
