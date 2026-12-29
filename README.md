# TD ImageFX Library

[![Verify repository](https://github.com/wenjunii/td-imagefx-library/actions/workflows/verify.yml/badge.svg)](https://github.com/wenjunii/td-imagefx-library/actions/workflows/verify.yml)

TD ImageFX Library is a versioned, extensible image-animation and video-effects system for TouchDesigner. Effects are immutable packages with stable interfaces, explicit processing contracts, compatibility metadata, and exact-version project locking. The aim is a library that can expand without silently changing finished shows.

The current source contains **96 current effect IDs across 18 categories**, backed by **124 immutable package versions**. Version 0.3.0 established the production-oriented transform, compositing, keying, matte, mask, color, blur, temporal, simulation, rack, browser, updater, release-tooling, and CI foundation; the unreleased source adds compatible Despill and Vignette slider fixes without replacing their retained predecessors.

Canonical repository: [github.com/wenjunii/td-imagefx-library](https://github.com/wenjunii/td-imagefx-library)

## Task cleanup

After verification, remove known disposable task files without another prompt:
one-off scripts, scratch copies, completed installer archives, abandoned partial
downloads and regenerable test files. Check exact targets and dependencies first;
age alone does not establish that a file is unused. Prefer the Recycle Bin and
report material cleanup. Keep source, cues, media, backups, active/shared models
and runtime environments. This is task-completion housekeeping, not a background
schedule or an in-show action.

New disposable files belong under `build/task-artifacts/<task>/`.
`tools/task_cleanup.py` records exact targets and fingerprints, previews cleanup
by default, and requires `clean <task> --apply --verified` to request the Windows
Recycle Bin. It refuses changed files, links, tracked files and paths outside
that task's folder; it has no permanent-delete fallback. See
[safe cleanup usage and limits](docs/task-cleanup.md). Never delete all of
`build/` or `.imagefx/`: they also contain required runtime data.

## Cue transitions

With the **Show Control** window in front, press **Spacebar** to GO. On Windows
the floating viewer works without clicking its contents again after switching
windows. If an inspector field or menu is active, click the left panel
background to leave it; Spacebar keeps its usual editing behavior.
Using the inspector's transport buttons returns focus so Space works again.
If the selected cue's track is still transitioning, GO waits for the track
instead of making you press again, including after a Continue chain.

The cue list highlights actual playback independently of selection: **green**
for playing/crossfading cues, **amber** when paused, and **blue** for the selected
standby row. A blue border keeps selection visible on a playing row. Held frames
show **HOLD** in teal; replaced cues return to neutral. Both the cue and its note
share the highlight, including multiple playback tracks and paged cue lists.

Saving a note on an already-fired cue no longer makes the next **GO** retry
that cue. In 4K Wall Processor mode the output opens separately from Designer,
so minimizing or closing Show Control does not lock you out of the main editor.

**Cue Editor > Visual Output Channels** selects channel 1, 2, 3, any pair, or
all three, separately from the internal **Playback / Audio Track**. A panorama
spans the selected channels from one renderer (1920×1080 per panel gives
3840×1080 for two channels or 5760×1080 for three at zero overlap). **Use Projection
Routing** retains older cues' destination presets. Explicit cue assignments also
take priority over Wall Output source fallback modes; they do not duplicate audio.
Native routing dependencies explicitly read the cue revision so changing cues
updates cached selectors without requiring a matching playback-track number.

Show Control's **Cue Editor > Projection Routing** stores a destination for each
visual cue: follow the show's routing, projector 1/2/3, any projector pair, all
three identical, or all three panoramic. Routing selections commit immediately
while stopped; use **Save Show** to persist them. The Routing tab now offers
**Follow Show Routing (Per Cue)** alongside the existing fallback layouts.
Explicit cue routes have first priority. Old cues follow the show by default. Direct displays and the 2×2 wall
use the same routed feeds; their physical display settings do not change.
See [per-cue routing](docs/show-control.md#per-cue-projection-routing).

Show Control's **Cue Editor > Visual Transition** offers **Crossfade** and
**Parameter Interpolation**. Interpolation moves numeric effect and color values
from the running look toward the incoming cue over **Fade / Transition Seconds**,
using Linear or Smooth easing. Compatible looks keep their media playhead,
animation phase and feedback history. Media, routing, seed or effect-selector
changes use a crossfade. Old shows keep Crossfade by default. See
[cue transition controls](docs/show-control.md#change-parameters-during-a-cue).

## Pre-show readiness and warm-up

The main `TD_ImageFX_Library.toe` was rebuilt with clean defaults on 2026-12-29.
It includes Warm Up Entire Show, Smart Auto-Preload, Rehearsal Log, Spacebar GO,
blackout rows that show DONE while the output stays black,
wall-window recovery, GO after saving Cue Notes, and running-cue editor fixes,
in addition to the running-cue highlights, routing, high-resolution
review and panoramic Final Crop improvements. Local rebuilds keep their previous
TOE in a timestamped backup; external show JSON and media are unchanged.
The distributable contains no personal show cues, character artwork or motion media.

Show Control now has a **Pre-Show Check** section: check media/workflow paths,
selected render GPU, output/display configuration, blackout, audio and AC power,
then **Sample Current Performance** for FPS, frame-time, dropped frames and GPU
memory. These are local snapshots, not hardware certification; no check opens
outputs, unmutes audio, changes cues or releases blackout. Use **Open Full Report**
for details and repeat the sample with your actual running show.

For a visual check before rehearsal, use **Pre-Show Check → Warm Up Entire
Show** with transport stopped, both blackouts on, audio off and output windows
closed. **Open Warm-Up Report** shows preparation time, rendered size, sampled
GPU usage, errors and skipped rows. **Cancel Warm-Up** preserves completed
rows. This tests pictures, not audio or live cameras, and does not run GO.
Still preload the opening cue and wait for **READY**. See the
[warm-up guide](docs/show-control.md#warm-up-entire-show).

For a longer run, choose **Pre-Show Check → Start Rehearsal Log** before GO.
It tracks each cue's wait, first rendered frame, transitions, timeline drops
and peak GPU memory, with real-time recorder drops listed separately. After
stopping transport and any recording, use **Stop & Save Rehearsal Log**.
Reports stay local in `.imagefx/rehearsals/`; they do not contain media or
cue notes. Use **Open Rehearsal Log** for the in-session summary or **Last Local
Log** to find the full JSON. See the [operator guide](docs/show-control.md#rehearsal-log)
and [off-air verification](docs/control-validation.md#rehearsal-log--2026-11-27).

After saving a log, run `py -3.11 tools/review_rehearsal.py --latest` from the
project folder. **Rehearsal Review** shows which cues and transitions to replay
first, keeps intentional waits separate from performance findings, and reports
timeline and encoder drops independently. It reads only the saved log; it does
not open TouchDesigner or change your show. See the [Rehearsal Review guide](docs/show-control.md#rehearsal-review)
for using a specific saved log or printing a JSON report.

Visual cues now warm up over **3 rendered frames** by default (adjustable 1–12)
before becoming ready. Cue animation clocks are not advanced by this preparation.

For faster GO, open **Show Control → Transport**:

1. Turn on **Smart Auto-Preload** (off by default). Leave **Adaptive Preload
   Budget** on so ImageFX reduces preparation work when frames run long.
2. Select the first visual cue, press **Preload Selected**, wait for **READY**,
   then press **GO** or Space. When the fade finishes, ImageFX prepares one
   eligible visual cue in the background without starting it.
3. Watch **Visual Standby** or the cue row: **IDLE** means unloaded, **PREP**
   means loading, and **READY** means warmed up. GO during PREP reuses that
   work. **WAIT** means a cue has been requested but is waiting for timing or
   a track. For **ERROR**, check the media and retry **Preload Selected**.

Use **Preload Selected** for audio cues, movies with audio enabled and live
camera cues. Smart Auto-Preload skips these and does not look past them.
Existing shows need no conversion. In two warmed 5760 × 1080 off-air runs, GO
to first render took **32 ms** with a ready cue versus **219–250 ms** loading
on GO. Cold preparation dropped 14 timeline frames, so rehearse first. See
[standby behavior](docs/show-control.md#smart-auto-preload) and
[test conditions](docs/control-validation.md#smart-auto-preload--2026-12-12).

Live wall/review recording has **Live Render Warm-up**, default 2 seconds, before recording.
Wait for **RECORDING** before GO to capture the cue's beginning; the warm-up itself
is not recorded and never rewinds the show. Encoder dropped-frame warnings remain
visible. See [the pre-show checklist](docs/show-control.md#pre-show-check).

## Dance-driven flow forces

`ink_dream_flow`, `ink_brush_flow` and `ink_radial_flow` include an optional,
off-by-default **Dance Forces** treatment. Prerecorded or explicitly started live
camera motion pushes and swirls the existing pattern, with camera-motion
compensation, smoothing, release, body/hand/foot weights and adjustable **Fade In**.
CUDA prepares prerecorded motion once; cue playback steers the flow's internal
motion on the GPU. The source image, paper and canvas framing are not warped.
**Directional Push** and **Flow Speed Response** adjust direction and local speed
independently; disabled Dance Forces retains the original flow.
**Force Response Delay** (0–5 seconds, default 0.75) makes local pushes, direction
changes and speed changes build gradually without retiming the dancers or
changing composition. Set 0 for the original immediate response; 1.5–2 seconds
is a gentler starting point. It is saved in cue looks and supports live editing.
**Dance Influence → Force Coordinate Space** now defaults to **Follow Pattern
Composition**: the force area and travel follow Pattern Scale, Center, Rotation,
and Stretch, with a soft local boundary. **Full Canvas (Legacy)** retains the
previous mapping. Both modes work in cue looks, A/B layers and panoramic output.
Dance Force activation now prepares recorded playback in the background and
starts **Fade In** when it is ready, without blocking the pattern's render thread.
A fresh-history gate prevents a previous force frame flashing on re-trigger.
Recorded playback now samples Dance Force once per frame for both motion
passes, reducing the cost of running two looks during a crossfade. Motion,
glitter, and cue timing are unchanged. Existing prepared motion and cue looks
work without any re-analysis or edits. In the December 11 build, two off-air
5760 × 1080 runs of a three-second crossfade at a 60 FPS target each dropped one
frame. See the [test scope and results](docs/control-validation.md#recorded-dance-force-playback--2026-12-11).
The existing puppet also has a separate **Fade In** control after its trails.
Older cues that predate these motion features now retain the matching main/A/B
workflow's prepared local motion files when recalled or played. Effects remain
off until enabled; existing cue files and values are never replaced. Use
**Update Cue Look**, then **Save Show**, to commit newly enabled motion.
See [Dance Forces setup, cue timing and limits](docs/dance-forces.md).

## Dance Puppet cue module

The optional `dance_puppet` workflow stage uses the connected 2.5D rig with
black bodies and pale linework, complete-body/cropped framing, adjustable
colors/opacity, transparent output, and optional feedback trails. It starts
disabled. Place it after a backdrop effect and enable **Over Upstream Effects**
to layer the figures over that effect. Its settings and prepared movie are
captured by Show Control, including Recall Look and Edit Running Cue.

**Characters / Projection Mode** selects both figures, the fan figure alone,
or the chain figure alone. Prepared solo clips have independent fixed framing
and identical timing. **Animate Preview** starts at zero; **Pause Preview** and
**Resume Preview** hold/continue without jumping. New preparation can remove
estimated source-camera pan/roll/zoom while preserving the dancers' travel.

Layer Composite now accepts **Independent Effects A/B** for either layer.
Its **Top Canvas / Panoramic Placement** can keep the foreground in a 1920×1080
Left, Center or Right area while the backdrop fills the panoramic canvas.
The **Effects A** and **Effects B** pages select any module or rack slot and
open its complete controls in the correct independent branch. Puppet trails
retain alpha as a top layer; Trail Amount controls strength without shortening
the selected trail half-life. Show Control uses a **Show Control Section**
dropdown instead of crowded tab headings, with aligned cue/notes rows.

Prerecorded motion is analyzed locally and prepared as a 60-fps Hap Alpha movie;
cue playback does not run pose inference. **Motion Files → Analyze New Video
and Build** accepts another two-dancer clip. **Live Camera** is an explicit,
local-only mode using a separate GPU-enabled Python process; loading a cue never
opens a camera. Live tracking is not equivalent to the prepared 60-fps playback
and needs rehearsal with the actual camera and choreography.

Recorded puppets restart at cue-relative time zero on every GO/replay/Go Back,
including independent layers A/B; a later captured preview phase is ignored for
playback. Motion In Point, speed, Loop and Pause/Resume still apply. Other effect
clocks and saved looks are unchanged, and camera sessions are not restarted.

See [Dance Puppet setup, cue creation and character profiles](docs/dance-puppet.md).

This workstation's puppet analysis/live worker now uses **RTX 3080 Ti + CUDA**.
TouchDesigner effects/compositing use the RTX through Vulkan; the external
puppet renderer uses OpenGL on the same RTX. Start the project with
`./tools/start_imagefx_rtx.ps1` for explicit GPU affinity. Rigging, camera
stabilization, file handling and Hap Alpha encoding still use CPU code.
See [GPU setup and verification](docs/dance-puppet.md#rtx-and-cuda-routing)
for the isolated worker, fallback protection and measured limits.
The v3/v4/v5 standalone prototypes and original artwork remain local. Character
atlases, motion/video files, models and personal cues are not release assets.
The clean distribution includes the modules with motion disabled and media
paths empty; configure your local worker and media before enabling them.

## Edit a cue while it is running

Press **Edit Running Cue** to open **Look Editor** for the only playing visual
cue without changing what's armed for GO. If several visual cues are playing,
select the desired **PLAY** row first. In **Look Editor**,
choose **Effect Module → Edit Controls**. The cue stays on air, and changes appear
immediately in Projector Review and the mapped projector/4K Wall feeds. No Stop or
Recall is needed; its video, audio and animation clocks keep running.

Choose **Update Cue Look** to keep the settings, or **Cancel Changes** to restore
the pre-edit settings without rewinding. Update preserves the cue's original
starting phase and timing. **Save Show** writes committed edits to JSON and now
works during playback. If the cue ends or is replaced, its value-only draft stays
available for Update/Cancel; it never edits the next cue. See
[running-cue editing and limits](docs/show-control.md#edit-the-running-cue-live).

## Optional Particle Field conversion

In `ink_dream_flow`, `ink_brush_flow` and `ink_radial_flow`, **Particle Field →
Particle Field Enabled** starts **off**. Off retains the original renderer,
composition, motion, palette and defaults. On converts the existing foreground
(including currents, wisps, glow, dot patterns and glitter) into discrete points
inspired by `reference_particle_field`; it does not replace the flow generator,
reseed it, or reset the animation clock.

The same page provides **Particle Columns** (8–500), **Point Shape** (round,
square, spark), **Point Depth Variation**, **Field Cell Fill** and **Field Point
Size**. These are independent of the original pigment-particle controls and do
nothing when the conversion is off. Background paper/input/transparent settings
remain available. Old cues without the new switch stay in their original style;
Capture/Update Cue Look saves the optional conversion with the look.
See [shared controls and compatibility](docs/ink-dream-flow.md#optional-particle-field).

**Point Motion Speed / Reverse** now moves the actual points along the flow,
not just their colors. It starts at 0 (hold, preserving existing looks); try 1
for motion or a negative value for reverse. Rate changes are continuous and cue
looks retain the point phase. The underlying flow composition stays unchanged.

All three modules also have a separate **Feedback** page, **off by default**:
trail mix, retention/decay, zoom, rotation, X/Y offset and **Reset Feedback**.
It works with or without Particle Field. Cue loads clear old trails; settings
are saved, GPU history is not. See [feedback behavior](docs/ink-dream-flow.md#optional-feedback).

To try it: enable the flow module, turn on **Particle Field Enabled**, set
**Point Motion Speed / Reverse** to 1, then enable **Feedback** for trails.
Use **Reset Feedback** to clear the trails without changing the flow settings.
Leave both optional switches off to retain the original appearance and movement.

## Flowing dot patterns

**Ink Dream Flow, Ink Brush Flow and Ink Radial Flow** now each include
**Dot Pattern** and **Dot Pattern Motion** pages: curved, staggered dot sheets
with adjustable colors/opacity, density, size, softness, ellipse shape,
row offset, folding, rotation, depth shading, seed and independent speed/reverse.
Overlay the existing animation, mask dots to ink/wash/particles, or select
**Pattern + Own Background** with **Full Frame** for a pink-on-black look like
the reference. Animated and static glitter can use **Dot Pattern** as their
surface. The new layer starts off and is included in captured show looks.
See [pattern controls and examples](docs/ink-dream-flow.md#flowing-dot-pattern).

All three modules also have **Timing → Animation Speed (1 = Original)**:
an independent 0–10× multiplier for their generated animation and shimmer.
Default 1× preserves existing looks and all individual speed settings; 0.5×
slows the animation and 2× speeds it up. Changing speed preserves the current
frame without a composition jump; 0× holds it, and increasing speed resumes it.
Cue looks retain both the speed and the rendered animation position.

## Color replacement and two-image layouts

**Color Switch** selects an input color and replaces it with another, with
RGB/hue matching, tolerance, soft selection edges, shading preservation, amount,
and an input-color sampling button.

**Two-Image Composition** combines two images or silent videos with preset/manual
split ratios, crop-aspect presets, manual trims, fit/fill, opacity and placement.
Each source has its **own effect workflow and eight-slot rack**; cue capture and
off-air look editing retain both. Side-by-side, top/bottom, picture-in-picture,
overlay and manual layouts are supported. Both modules start disabled.
See the [color and composition guide](docs/color-switch-composition.md).

The dance-driven backdrop audition is not included in these changes.

## Show control (rehearsal preview)

The TOE now includes `/project1/imagefx_demo/show_control`: a clickable cue panel
for local images, videos, stereo audio, captured effect/rack looks, parameter
automation, timestamps, pre/post waits, crossfades, GO, pause/resume and stop.
**Go Back** replays the previous enabled cue without blanking the output during
preload. **Add blackout** inserts a timed, fadeable blackout cue for all visual
tracks or the selected track; audio continues and the confidence UI stays
visible. The next visual cue fades its track back up. See
[cue navigation and blackout](docs/show-control.md#go-back-and-blackout-cues).
Three configurable 1080p–4K outputs support identical, panoramic or independent
content, corner pinning, crop, rotation, gamma/brightness and edge fades.
Audio and audience outputs start disarmed. Show JSON and media stay local.

**Projector Review** shows the three final feeds inside Show Control, with
automatic Output Mode routing, blackout/window status and enlarged views. **Export Video**
renders a selected visual cue or off-air look draft to a silent MP4/MOV, with
duration, FPS and 1080p/4K/custom resolution controls. It uses an isolated copy,
requires stopped playback/closed output windows, and never overwrites an export.
**Export Projection Channels** can follow the selected cue's routing or export
a chosen projector/pair/all three. It writes synchronized per-projector files;
panoramas keep their original slices, including nonadjacent channel pairs.
Resolution applies to each file. Full Cue Canvas retains the unsplit export.
**Export Source → 2x2 Wall + Confidence / Real-Time** additionally records the
complete 3840×2160 processor canvas (P1/P2/P3 plus confidence monitor). It keeps
live cue playback and mapping intact, includes **Stop Recording & Save**,
and reports encoder dropped frames. Physical output windows must stay closed;
this is silent rehearsal capture, not an offline whole-show render.
**Export Source → Projector Review / Real-Time** records the picture selected in
Projector Review (three-up, one projector, confidence or the full wall) at its
native resolution. It includes displayed mapping/blackouts, not Show Control UI,
and supports warm-up, Stop Recording & Save and dropped-frame reporting.
For live H.264/H.265 capture, **Live Encoder Quality → Balanced** is the default;
Fast provides more encoding headroom, and High retains the costlier quality mode.
Live capture uses zero B-frames and avoids redundant full-canvas rendering.
Wait for **RECORDING** before GO. Encoder opening can still cause a startup repeat;
the actual dropped-frame count is retained, not cleared or concealed.
This does not lower resolution/FPS or change offline export quality. A 60 FPS
setting is not a guarantee: the live effects and encoder must both sustain it.
In **Projector Review → Three-Up Resolution / Per Projector**, choose 720p,
1080p (default: **5760×1080** total), 4K per projector, native feeds or custom
cells. Enlarged review/recording uses the full-quality branch; the small embedded
preview uses a separate thumbnail. Cells letterbox without stretching. Use H.265
for the standard full-HD three-up export, or Motion JPEG above 8192 pixels wide.
**Resolution → Panoramic / Full 3-Projector Canvas** exports a saved cue or
current look draft as one wide movie (normally **5760×1080**), before projector
splitting/mapping, without a confidence quadrant. It follows panel size/overlap;
Auto media fit crops proportionally without stretching. Choose **MP4 / H.265
HEVC (NVIDIA GPU)** for the standard 5760×1080 panorama on the RTX 3080 Ti
(Commercial/Pro license). H.265 supports up to 8192 pixels per axis; use
**MOV / Motion JPEG** for larger canvases. This offline preset does not change
your live output layout. See the [review/export instructions](docs/show-control.md#export-a-visual-cue-to-video).

**Review View → 2x2 Video Wall / Full 4K Canvas** previews the exact packed
processor output, including the confidence quadrant. Auto chooses this view for
wall mode; side-by-side and individual-projector views remain available. Enlarge
opens the full-resolution operator viewer without opening a projector window.

**Show Control → Output Mode** offers **Direct Displays** (one window per
assigned projector, with per-output render sizes) or **4K Wall Processor**
(one fixed 2×2 UHD frame). Check/Open/Close controls are explicit, preview follows
the selected mode, and changing mode closes the windows without changing cues
or releasing blackout. All display assignments start unassigned; set them when
the venue hardware is connected. See [output setup](docs/show-control.md#output-mode).

**Output Mode → Canvas Layout → Panoramic (one wide canvas)** spans one cue
across all three projectors, left/center/right, with either delivery mode.
Choose **Shared Canvas Cue Track** to match that cue's track. A 1920×1080 panel
setting renders one **5760×1080** canvas; the wall processor packs its three
1080p slices into Q1–Q3 and keeps confidence in Q4. Identical and Independent
layouts remain available. Canvas settings, overlap and track selection are
saved by **Save Show**. See [panoramic setup](docs/show-control.md#one-cue-across-three-projectors).

The main design workflow automatically follows that canvas too: **imagefx_demo →
Output → Follow Show Canvas Resolution / Fit** is on by default. **Canvas Media
Fit → Auto** proportionally scales and crops media to fill a panorama without
stretching; other layouts use letterbox fitting. You can explicitly choose
Fill / Crop, Fit / Letterbox, or Stretch. Turn Follow Show Canvas off to restore
the main workflow's unchanged manual HD / 4K / Custom size and Source Media fit.

**Show Control → Wall Output** now exposes the processor settings directly in
the cue panel: both show/wall blackouts, feed enable, sources/fit, calibration,
confidence/diagnostics, display selection and Check/Open/Close buttons. These
are two-way links to `imagefx_demo/wall_output`; either control surface updates
the other. Adding the tab does not release blackout or open a display.

**Show Control → Projection Mapping** selects a projector and opens organized
Shape, Mask, Edges and Output controls: corner pinning, crop, rectangle/ellipse/
image masks, inversion, mask feather, per-edge fades and blend curves.
**Draw Custom Mask (Mouse)** opens a click/drag polygon editor: up to 32 points,
concave outlines, edge insertion, delete/undo, soft edges and inversion. Drafts
stay off-air until Apply Mask; Save Show persists the applied polygon. It works
with direct displays and all wall source modes, keeps the confidence quadrant
unmasked, and stores calibration with Save Show. See [projection mapping](docs/projection-mapping.md).
Each mapping section has a reset, with full resets for the selected projector
or all three. **Save Mapping + Cues to Show File** is a shortcut to Save Show;
applied polygons and all projector calibration are restored by Load Show.
Resets leave routing, cues, output mode and blackouts unchanged.

For a 2x2 video-wall processor, this module packs a
3840x2160 stream as P1 left / P2 center / P3 right / confidence monitor in
top-left / top-right / bottom-left / bottom-right order. Each quadrant is exactly
1920x1080. The confidence quadrant contains three 16:9 previews, FPS, frame time,
GPU memory and cue status. See the [4K wall-output guide](docs/wall-output.md).
The processor display must be explicitly selected; no wall window opens on load.

Open `TD_ImageFX_Library.toe`, enter `imagefx_demo`, then right-click
`show_control` → **View**. Follow the [show-control guide](docs/show-control.md)
for cue creation, display layout, audio and rehearsal testing. The right-hand
inspector explicitly excludes built-in container parameters, keeping its dropdown
arrows and file-picker `+` buttons visible at normal text size. This is an initial
native TouchDesigner workstation, not QLab or a show-readiness certification;
physical output capability and sustained multi-display/audio performance still
need rehearsal on the actual hardware.

Captured looks are editable from the **Look Editor** tab: **Recall Look →
Effect Module → Edit Controls → Update Cue / Save as New Cue / Cancel Changes**.
**Open Preview** opens a resizable, aspect-fitted preview of the recalled look.
This operator window stays on top while resizing, including panoramic cues;
close it with its title-bar X when you finish previewing.
Resizing or maximizing it does not crop, stretch, pan, or change the cue's render
resolution. The menu includes every
workflow module, workflow switches, and the eight individual rack slots.
These shortcuts edit only the cue draft, not the main designer. It starts off-air;
**Show Live Look** auditions it on the selected **Live Look Target Track** through
the existing projection mapping, Direct/4K Wall output and Projector Review.
Blackouts still apply. **Stop Live Look** leaves the draft open; Update/Save New/
Cancel and STOP ALL disarm the audition. Nothing changes the cue until Update.
**Cue Notes → Save Cue Notes** stores per-cue notes without restarting playback
or committing a look draft. Saved notes appear next to each cue in the **Notes**
column; select either cell to edit that cue's full note in **Cue Notes**.
**Save Show** persists committed edits and notes;
new copies start disabled to avoid accidental triggers.
Show files support up to **64 MiB / 1,000 cues**, including independent A/B looks;
strict validation and automatic backups are retained.
Updating an **off-air recalled** cue retains a **saved/frozen preview** and captures the current
procedural animation phase plus its running/frozen state. Recall Look reopens
that phase instead of resetting the ink pattern; GO and offline export use the
same clock. Use **Save Show** to persist the updated look.

Cue preparation now runs off-air in small batches and reuses unchanged rack
packages. Wait for **READY** after **Preload**, then press **GO**; an unprepared
GO waits for media and the first rendered frame. The outgoing cue stays on
screen until the incoming look is ready. A positive cue **Fade** makes a crossfade;
zero still means an intentional cut. Saved effect Time Scale is honored during
playback. After a completed blackout, GO/Go Back fade from black into the target
cue's own starting state, without revealing the previous cue's last image. This
also preserves the saved animation phase and video in-point, including frozen
or reversed animation. Recall Look starts at the saved animation
phase (zero for older looks that have not been recaptured).
The dedicated `validate_cue_playback.py` test compares rendered custom ink looks
and transition frames at 1080p. Cold shader compilation, video decoding and
sustained three-channel GPU load still require rehearsal on the show laptop.

The show-control audit covers all 22 editor fields, the original 63 mapping/grade/flip
controls plus the expanded masking/reset controls, 54 pulse dispatch routes and
nineteen panel buttons. Regression checks
protect fade-from-black, running-cue preload, stop/follow cancellation and invalid
mapping saves. Hardware arm/device/window controls are wiring-tested only; the
automated suite deliberately does not open audience output or play audible sound.

**Continue / Follow fix (2026-10-23):** an automatic next cue now stays **WAIT**
while its track is crossfading or its standby deck is reserved, then plays when
available. Other tracks continue independently. Follow still requires a nonzero
Duration and respects Post-Wait plus the next cue's Pre-Wait. Pause and Stop
also control queued requests; missing media still reports ERROR. The fix adds
20 portable regressions and 35 native rendered-image checks.

The **2026-10-28 clean-publication recheck** passed 717 portable tests (four
expected Windows symlink skips), 121 optional puppet tests, 29 blocking native
groups (6,609 checks), 17 real-frame groups (590 checks), and focused motion,
older-cue, preview and export checks. All 24 finished export fixtures decoded
correctly. The 30-fps H.264 wall recorder still reported 10 startup dropped
frames; physical camera/projector/audio and sustained show-load testing remain
rehearsal tasks. Personal cues/media stay local. See the
[current validation record](docs/control-validation.md) for coverage and limits.

The **2026-10-25 panoramic-output recheck** passed 28 blocking groups (5,758
checks), 17 real-frame groups (590 checks), 29 saved-file startup checks and
600 portable tests (four expected Windows symlink skips). It verifies automatic
5760×1080 sizing, proportional media cropping, normal-layout/manual-size return,
cue/deck identity, and correct three-feed/4K-wall pixels. The native audit now
refuses to disturb active cues, drafts, exports or physical output windows.
See the [current validation record](docs/control-validation.md) for scope and
remaining hardware/performance limits.

The **2026-10-23 full revalidation** passed all 28 blocking groups (5,412 checks),
15 real-frame groups (385 checks), and 548 portable release tests (four expected
Windows symlink skips). The 1080p checks cover custom ink Recall/GO, unchanged
on-air pixels during standby preparation, crossfade endpoints/midpoints,
continuous Animation Speed, Update Cue Look, live-draft routing, Continue/Follow
and per-cue Notes rows (including pagination, selection and saved full text).
The clean TOE and all core TOXs were rebuilt; personal shows remain local.
Preparation is frame-budgeted but an indivisible GPU/decode operation can still
exceed a frame: this rerun measured a maximum 7.5 ms preparation step, while an
earlier run reached 65.4 ms. Preload
before a timed entrance and rehearse the actual three-channel workload.
The short UHD wall recording test also reported 10 dropped frames at 30-fps
H.264 (zero in the 25-fps MJPEG fixture); see the
[current validation record](docs/control-validation.md) before show use.

The **2026-10-20 clean-release control audit** passed all 27 native validators,
11 real-frame groups (196 checks), and 462 portable release tests (4 expected
Windows symlink skips). It covers all 96 effects, 511 numeric controls,
116 toggles and 14 reset pulses, plus 830 two-way module/rack binding checks.
The Look Editor navigation passed 64 checks; projector review/export passed
14 checks and five independently decoded H.264/Motion JPEG clips, including 4K.
The wall recorder passed completion, Stop & Save and Cancel checks; three finished
UHD clips decoded with correct projector quadrants and confidence diagnostics.
The 30 FPS real-time test reported five startup drops; its warning is retained,
so sustained recording and venue performance still require rehearsal.
The audit also fixed review/export refresh hiding the Projection Mapping tab.
That clean-release TOE had no personal cues or media. The later, local Dance
Puppet integration described above adds a prepared example cue to this
workstation's main TOE; it is not a new clean distribution artifact.
See the [validation record](docs/control-validation.md) for coverage and hardware
limits, and the repeatable audit commands below.

## Effect catalog

The earlier v3/v4 dance-puppet auditions remain isolated prototypes. The later
approved Dance Puppet integration is an optional workflow stage, not one of
the 96 versioned effects below. Its artwork, motion models, prepared movies
and example show remain local.

The rejected dance-driven backdrop audition remains local and outside the
production workflow and release tests.

Package manifests under `packages/` are authoritative for versions, inputs, parameters, processing requirements, image behavior, provenance, assets, licenses, and compatibility. Discovery surfaces select the highest SemVer for each effect ID. Exact historical versions remain addressable for project locks and reproducible shows.

| Category | Count | Included techniques |
| --- | ---: | --- |
| Blur | 9 | Bilateral, bokeh, box, chromatic, depth-aware, directional, Gaussian, radial, tilt shift |
| Color | 13 | CDL, channel mixer, curves, duotone, exposure, gradient map, HSV, levels, lift/gamma/gain, 3D LUT, posterize, temperature/tint, tone map |
| Composite | 5 | Alpha composite, blend modes, channel shuffle, edge extend, matte composite |
| Distortion | 10 | Bulge/pinch, displacement and flow warps, kaleidoscope, lens, mirror, polar, ripple, twirl, wave |
| Glitch | 5 | Block and slice shifts, digital noise, RGB split, scan tear |
| Key | 4 | Chroma key, despill, difference key, luma key |
| Light | 3 | Bloom, edge glow, glow |
| Lighting | 1 | Normal lighting |
| Mask | 4 | Gradient, noise, radial, and shape masks |
| Matte | 4 | Alpha repair, dilate, erode, feather |
| Motion | 1 | Optical-flow warp |
| Sharpen | 2 | Sharpen, unsharp mask |
| Simulation | 4 | Cellular automata, fluid ink, particle advection, reaction diffusion |
| Spatial | 1 | Depth parallax |
| Stylize | 10 | Edge detect, emboss, frosted glass, halftone, ordered dither, pixelate, scanlines, sepia, VHS, vignette |
| Temporal | 10 | Echo, feedback variants, frame blend, motion smear, recursive zoom, stutter, temporal glitch, time displacement |
| Transform | 6 | 2D transform, corner pin, crop/feather, fit/fill, perspective warp, tile/repeat |
| Transition | 4 | Directional, luma, noise-dissolve, and radial wipes |

The latest-version processing view is:

| Model | Count | Meaning |
| --- | ---: | --- |
| `single_pass` | 68 | One shader stage with no retained history |
| `multi_pass` | 14 | Two or more ordered shader stages |
| `temporal` | 10 | Stateful frame processing with declared history |
| `simulation` | 4 | Stateful iterative processing with simulation history |
| `adapter` | 0 | Reserved for native, Python, network, or external-runtime adapters |

The 30 new v0.3 effects are:

- Transform: Transform 2D, Crop Feather, Corner Pin, Tile Repeat, Fit Fill, Perspective Warp.
- Composite: Blend Modes, Alpha Composite, Matte Composite, Channel Shuffle, Edge Extend.
- Key: Chroma Key, Luma Key, Difference Key, Despill.
- Matte: Dilate, Erode, Feather, Alpha Repair.
- Mask: Gradient Mask, Radial Mask, Shape Mask, Noise Mask.
- Color: Curves, Color Decision List, Tone Map, LUT 3D.
- Blur: Bilateral Blur, Bokeh Blur, Depth-Aware Blur.

These packages remain intentionally `experimental`: native compilation, preview, baseline, and benchmark coverage have passed, but representative media, edge cases, production resolutions, color pipelines, GPUs, and drivers still require project-specific qualification. A large catalog is not the same as a production guarantee.

## v0.3 production foundations

### Richer package contracts

Schema version 1 now supports additional, backward-compatible metadata:

- semantic input/output roles for source, second image, mask, depth, normal, flow, displacement, state, and data routing;
- explicit input/working/output color spaces, scene/display/data reference, alpha representation, pixel-format policy, and sampling behavior;
- deterministic, seeded, time-dependent, external, or nondeterministic execution declarations;
- temporal reset strategy, reset target, resolution/input-change behavior, and warmup frames;
- separate `state_pass` and `render_pass`, pass scale, iteration count, and optional quality tiers;
- provenance, source revision/attribution, declared examples and presets, and known limitations.

Older schema-v1 manifests remain loadable. If they omit a new field, the UI labels that part of the contract as legacy or unspecified instead of inventing a production guarantee.

### Correct stateful execution

All ten temporal and four simulation effects now have immutable `1.1.0` packages. They declare separate private state and public render passes, a working reset pulse, deterministic or fixed-step behavior where promised, and explicit reset/warmup metadata. The runtime uses retained history rather than exposing simulation state as the display result. Older `1.0.0` versions remain available for locked projects.

### Rack routing and control

The eight-slot rack has one primary image path plus six semantic auxiliary buses: second image, displacement, depth, normal, flow, and mask. Inputs route by manifest role/semantic; unsupported non-TOP or unknown auxiliary roles fail visibly. Stateful Reset targets every declared history node, including a compatibility fallback for legacy components. **Auto Time** can be disabled and replaced with an explicit **Manual Time**, and the default slot binding uses rack modulation correctly.

### Browser diagnostics

The browser source adds channel, processing-model, capability, input-readiness, available-input, and sorting controls to the existing search/category/tag/favorite filters. Selected-effect details expose descriptions, parameters, image contracts, compatibility confidence, required buses, quality metadata, and a preview path. The native build initializes and validates the first 512×288 preview, and later selections reload it automatically. Effect components are loaded lazily instead of keeping the entire catalog resident.

## Repository map

| Path | Purpose |
| --- | --- |
| `packages/` | Immutable packages at `packages/<package-id>/<version>/` |
| `schemas/` | Machine-readable package, feed, state, and lock contracts |
| `src/tdimagefx/` | Validation, registry, compatibility, updater, archive, state, lockfile, and CLI logic |
| `touchdesigner/` | TouchDesigner extensions, callbacks, native builder, and reusable core component sources |
| `integrations/embody/` | Project-scoped TD knowledge, Envoy live-QA contract, and safe harness setup |
| `tools/` | Effect scaffolding, release and offline handoff packaging, gallery/benchmark generation, and repository verification |
| `.github/workflows/` | Lightweight PR/main safety check, manual compatibility matrix, and prepare-only release automation |
| `tests/` | Unit and integration checks that do not require a live TouchDesigner process |
| `docs/` | Architecture, setup, authoring, security, gallery, benchmarks, coverage, and references |

## Install and build

Clone the complete repository; do not copy a `.toe` by itself:

```console
git clone https://github.com/wenjunii/td-imagefx-library.git
cd td-imagefx-library
```

The clean Windows release build used TouchDesigner `2025.32820` and validated all 96 current effects with 124 versioned effect `.tox` files, nineteen core `.tox` files, one library `.toe`, 96 previews, 96 visual baselines, and 96 benchmark samples.
That build report contains zero shader, preview, or builder errors.
A fresh repository run completed 1068 tests successfully; Windows environments
without symlink permissions may skip four link tests. The retired dance-driven
backdrop remains source/test-only and is not installed in the main TOE.
Install `requirements-test.txt` first (NumPy is used by motion-math tests, not by
the package core). The release TOE contains clean defaults, not personal cues,
private character artwork or prepared motion media. In-place patches and saved
personal cues are not a new full native-build certification; regenerate and
validate distributable artifacts before publishing a release. Read
[TouchDesigner setup](docs/touchdesigner-setup.md) to reproduce the native build
and [control validation](docs/control-validation.md) for measured results and limits.

The generated project targets TouchDesigner 2025. Validate the exact TouchDesigner build, operating system, GPU, driver, resolution, pixel format, and color pipeline used by your production system. Python 3.11 or newer is required for repository tooling; it is not required merely to use already-built native components.

### Prepare and verify an offline machine handoff

The 5090 example pins merged **#47**, the rebuilt TOE with **Warm Up Entire
Show**. One ZIP also includes Show Transfer Check, handoff verification, Pack
Show, Rehearsal Review, optimized recorded Dance Force, Smart Auto-Preload,
and the optional Codex defaults example and checker. No earlier ZIPs are needed.

```console
python tools/prepare_offline_handoff.py --revision 2aa7d6e5aa6018708a3c85f9d04e71428830222b --target 5090
```

The command verifies the complete committed checkout, including native build
hashes, and writes the ZIP, `SHA256.txt`, `INSTALL.txt`, and `handoff.json`
under ignored `build/handoffs/5090/2aa7d6e5aa60/`. **Already prepared?**
Append `--verify-only` to recheck it, or `--print-install` to verify it and
print the current checklist for that build without rewriting any files.
Neither preparation nor verification connects to the target. On Windows,
use `py -3.11` if `python` is older than 3.11.

**Playback needs no Codex configuration.** The ZIP includes only the public
example under `.codex/`. Keep the destination's MCP settings and skip the
[optional model setup](#optional-codex-defaults-for-imagefx-development)
unless you also develop on that machine.

Keep private show packs, recorded motion JSON and logs separate from the ZIP.
Use the destination's calibration. For a cold comparison, log a separate
first run **before** warming any cues. With transport stopped, both blackouts
on, audio off, outputs closed and no log running, use **Pre-Show Check →
Warm Up Entire Show**. Inspect **Open Warm-Up Report**, then start a new
Rehearsal Log. Preload the first visual and wait for **READY** before GO.
Test **Transport → Smart Auto-Preload** (off by default) and a recorded Dance
Force crossfade at the target's canvas size and FPS. Run Rehearsal Review
on the destination's own log. See the
[offline install and rollback checklist](docs/offline-handoff.md).

### Check a show before moving it

Run the read-only **Show Transfer Check** on a saved Show Control JSON. It works
with TouchDesigner closed. From PowerShell in the project checkout:

```powershell
py -3.11 tools/check_show_transfer.py ".imagefx/shows/YourShow.json"
```

It lists missing playback files and machine-specific paths by cue and layer,
including motion caches and projection mask images. Camera/CUDA, stereo and
projector setup are listed separately for the target. The report shows which
folders it checks, and a clean local result does not verify playback on the
destination. It does not copy media or edit the show. See
[how to read the report](docs/offline-handoff.md#check-a-saved-show).

### Pack a saved show for offline playback

**Pack Show** previews what an enabled show needs, then optionally creates a
private playback folder with relative paths and checksums. From PowerShell:

```powershell
py -3.11 tools/pack_show.py pack ".imagefx/shows/YourShow.json" --name your-show
py -3.11 tools/pack_show.py pack ".imagefx/shows/YourShow.json" --name your-show --write
py -3.11 tools/pack_show.py verify ".imagefx/show-packs/your-show"
```

The first command is a dry run that estimates disk space and reports blockers.
Each required asset is copied once. The original show and media are not changed.
This is a playback pack, not an
authoring backup or an application ZIP. The preview is off-air only: use a
separate [destination-calibrated copy](docs/offline-handoff.md#pack-a-saved-show)
before rehearsing on a different workstation.

### Credential safety

Never commit API keys, access tokens, passwords, private keys, `.env` files,
machine-local MCP configuration, the Embody Envoy registry, or licensed/private
media. Those paths are ignored, and the repository verifier now performs a
redacted high-confidence scan of every tracked file. Suspected values are never
printed into local or GitHub Actions logs.

Before staging, scan the complete tracked tree:

```console
python tools/check_credentials.py
```

After staging, scan the exact files intended for the next commit:

```console
python tools/check_credentials.py --staged
```

This guard complements GitHub secret scanning; it does not replace careful
review. If a credential is ever committed, revoke it immediately before
removing it from Git history. See [the security policy](SECURITY.md).

Reusable core components use component-relative callback and feedback-state targets, so slot selection, Parameter Execute actions, and temporal history continue to work after a `.tox` is imported, moved, or renamed.

The effect browser now reloads its selected preview one frame after project
startup or component creation. This prevents a valid gallery file from
appearing black/transparent until the first manual selection change.

### Optional Codex defaults for ImageFX development

To use GPT-6.3 Astra with Extra High reasoning in a trusted checkout, add or
update these two keys **above the first table** in the Git-ignored
`.codex/config.toml`. Keep any existing MCP settings. For a model-only setup,
these two lines are enough:

```toml
model = "gpt-6.3-astra"
model_reasoning_effort = "xhigh"
```

Check the saved defaults without starting Codex, MCP or TouchDesigner.
On Windows use the Python 3.11 launcher below; elsewhere use `python3` (3.11+):

```console
py -3.11 tools/verify_local.py --check-codex-model
```

This optional command compares the two settings with the
[public example](.codex/config.toml.example) without printing local values.
It does not run the full repository checks or confirm the active session.
Start a new session and check the model picker for availability. See
[Codex project configuration](https://developers.openai.com/codex/config-basic/)
and [reasoning settings](https://developers.openai.com/codex/config-reference/).
These defaults are not required for TouchDesigner playback or show transfer.

### Optional TouchDesigner knowledge bridge

For knowledge-grounded live inspection, use the separate [Embody, Envoy, and TD knowledge integration](docs/embody-envoy-integration.md). It combines the local TouchDesigner knowledge index with Envoy's live tools and a checked ImageFX project profile. Embody runs in an ignored QA harness, never inside the canonical builder-owned `.toe`.

The integration includes `integrations/embody/check_td_bridge.py`, which starts
the project-scoped MCP server through the official client, confirms the
`td-imagefx-library` contract, waits for the validated knowledge index, and
optionally requires a clean live Envoy connection. This distinguishes an open
TouchDesigner window from an actually reachable Envoy endpoint.

Use the Python interpreter in `td-knowledge-mcp/.venv`, not the assistant's
separate environment. The checker and configuration templates support MCP SDK
2.x and its six local tools, including passive server health. After updating
the ignored project MCP configuration, reconnect the client's MCP server.

The project-scoped MCP configuration follows the active instance in the
ImageFX harness's local `.embody/envoy.json` registry, including automatic port
changes after rapid TouchDesigner restarts. Before any Envoy tools are exposed,
the bridge verifies both `/project1/td_imagefx` and
`/project1/imagefx_demo`. A FlexGPU, FlexShow, or other open TouchDesigner
project is rejected, while the local knowledge and project-contract tools
remain available.

### Which TouchDesigner project should I open?

Open `TD_ImageFX_Library.toe` to use, demonstrate, or perform with the generated
library. Open the ignored
`integrations/embody/local/TD_ImageFX_DevHarness.toe` for effect development,
Embody/Envoy control, MCP-assisted inspection, and live regression testing.
Do not add Embody to the generated library project.

The harness does not synchronize directly into `TD_ImageFX_Library.toe`.
Synchronization is source-driven:

1. Finalize harness experiments in the tracked manifests, shaders, extensions,
   callbacks, or builder scripts.
2. Run repository and live validation.
3. Run `touchdesigner/scripts/build_project.py` from a separate blank,
   disposable TouchDesigner project to regenerate the canonical `.tox` and
   `.toe` artifacts.

`install_dev_harness.py` performs the other direction: tracked source and
compiled core components are loaded into the harness. It never saves either
project. Parameter or network edits that exist only in the harness remain
local.

The installer now requires the exact unnumbered harness identity. If
TouchDesigner opens `TD_ImageFX_DevHarness.toe` but its title shows
`TD_ImageFX_DevHarness.1.toe`, `.2.toe`, or another numbered name, use
**File > Save Project As**, select `TD_ImageFX_DevHarness.toe`, approve
replacement only for that ignored harness, close TouchDesigner, and reopen the
unnumbered file. Never approve replacement of `TD_ImageFX_Library.toe`.

## Use in TouchDesigner

The saved project starts with **Ink Flow Module Enabled**, **Apply Video Effects**,
and all eight **Slot Enable** switches off. Enable Ink Flow on the demo's
**Demo** page when needed. To use the rack, turn on **Apply Video Effects** there,
then enable the desired slots inside `fx_rack` (or press **Enable All**).
The selected effects and their parameter settings are preserved. The reusable
Ink Flow and FX Rack components and newly installed harness use the same off defaults;
loading an existing cue or rack preset still restores its saved enable settings.

Every visual module's **Enabled** switch is linked in both directions to its
matching switch on `imagefx_demo`. Use either control; each module stays
independent of the others. The same links work in recalled look drafts and
the A/B composition workflows, including after cue recall and reordering.
Inside `fx_rack`, **Master > Rack Enabled** mirrors **Apply Video Effects**;
switching it off bypasses the rack without clearing the eight slot settings.
Each loaded effect's **Enable** also mirrors its own rack **Slot Enable**.
Capture Look or Update Cue stores the current states; existing saved cues are
not changed until you explicitly update them.

### Output resolution

Select `/project1/imagefx_demo` and open its **Output** custom parameter page.
**Follow Show Canvas Resolution / Fit** is on by default: Show Control's Canvas
Layout and per-panel render dimensions determine the main workflow canvas
(1920×1080 normally, 5760×1080 in Panoramic with 1080p panels and zero overlap).
Effective Canvas / Media Fit reports the active values. Turn Follow Show Canvas
off to use **Resolution Preset**, which retains these manual options:

- **HD 1920 x 1080**, the default;
- **4K UHD 3840 x 2160**; and
- **Custom**, using the adjustable **Custom Width** and **Custom Height**.

Custom dimensions accept 16 through 8192 pixels per axis. The generated demo
source updates immediately when the preset or custom values change. A replacement
Movie File In, Video Device In, or other source TOP keeps its own processing
resolution through the effect chain. `out1_image` follows the last stage's size:
Final Crop can change it in Crop to Size mode, while Mask Outside and Fit Crop
preserve the incoming canvas. Show Control has separate per-output delivery sizes.

4K and large custom sizes increase GPU memory and cook time substantially,
especially with eight rack slots, particles, ink, Glitch Fusion, Color
Adjustment, Motion Studio trails, or the three reference-video modules enabled.
On a laptop RTX 3080 Ti, start
Motion Studio at one trail sample and raise it only after checking frame time.
Qualify the chosen combination on the target machine before using it in a
performance.

### Ink-flow fusion

The reusable `InkFlowFusion.tox` module combines two adjustable image treatments with an independently adjustable water-current particle layer:

- **Minimal Ink Work** produces restrained monochrome line work, dry-brush texture, warm paper, and controlled tonal marks.
- **Minimal Ink Wash (Shui-mo)** produces softer diffused washes, layered pigment values, pooled edges, granulation, and paper fibers.

Select `/project1/imagefx_demo/ink_flow`. On **Ink Visuals**, use **Ink Visual Enabled** and **Ink Style**, then tune mix, pigment strength, edge detail, wash spread, granulation, and paper texture. On **Ink Palette**, set the paper and pigment colors. On **Water Particles**, use **Water Particles Enabled**, then tune columns, size, flow speed/direction/distance, cross-current turbulence, random wandering, stretch, shape, opacity, ink mix, and seed. **Auto Time**, **Time Scale**, and **Manual Time** support live or deterministic animation.

The water-current field defaults to a sparse 32-column composition and accepts 8 through 500 columns. Increase it for denser pigment fields only after checking the target resolution and frame-time budget.

The visual and particle switches are independent:

| Ink Visual | Water Particles | Module result |
| --- | --- | --- |
| Off | Off | Original input |
| On | Off | Selected ink treatment |
| Off | On | Original input plus water-current particles |
| On | On | Water-current particles composited with the selected ink treatment |

The three reference-video stages run before Ink Flow and have separate demo
toggles. **Ink Flow Module Enabled** bypasses the entire ink-flow module. The
separate **Random Particles Enabled** switch controls `ParticleRandomMove.tox`
after ink flow, **Glitch Module Enabled** controls `GlitchFusion.tox`, **Color
Adjustment Enabled** controls the dedicated grading stage, **Motion Module
Enabled** controls `MotionStudio.tox`, and **Apply Video Effects** controls the
eight-slot rack after Motion Studio.

### Random-move particles

The reusable `ParticleRandomMove.tox` module turns any image TOP into a GPU
particle field. Every particle samples the source image and follows
deterministic seeded motion. Its controls now cover:

- density, size variation, aspect, rotation, spin, softness, and hollow amount;
- eight shapes: Circle, Square, Diamond, Triangle, Hexagon, Ring, Star, and Line;
- eight motion modes: Orbit, Wander, Wave, Swirl, Fountain, Rain, Explosion,
  and Flow;
- speed variation, move amount, jitter, two-axis drift, turbulence, scatter,
  pulse amount/rate, and seed;
- source blend, per-particle source-sample offset, opacity variation,
  background RGBA, and automatic or manual time; and
- particle tint RGBA, tint amount, hue/hue variation, saturation, and
  brightness.

With **Ink Flow Module Enabled**, **Glitch Module Enabled**, and **Color
Adjustment Enabled** off, the random-particle and rack switches produce:

| Random Particles Enabled | Apply Video Effects | Result |
| --- | --- | --- |
| Off | Off | Original image |
| Off | On | Original image through the eight-slot rack |
| On | Off | Random-moving particles only |
| On | On | Random-moving particles through the eight-slot rack |

Select `/project1/imagefx_demo/particle_random_move` to tune random-particle
controls. **Effective Time** is intentionally read-only because it reports the
resolved Auto/Manual time; animate with **Auto Time**, **Time Scale**, or
**Manual Time**. The default 96-column grid produces about 5,000 particles for
a 16:9 source. The shader uses a fixed 5x5 search neighborhood and bounded
displacement, so work remains bounded; reduce **Particle Columns** first when
qualifying 4K or multi-output shows.

**Particle Columns** ranges from 8 to 500. At 16:9, the 500-column
maximum represents about 140,000 particles; use it when the target resolution
and frame-time budget have been qualified.

### Glitch Fusion

The reusable `GlitchFusion.tox` module adds 24 bounded, single-pass GPU glitch
styles: RGB split, block shift, slice tear, digital noise, pixel sort,
datamosh, VHS tracking, scanline jitter, macroblock, signal dropout, frame
jitter, rolling sync, channel swap, color quantize, bit crush, mosaic
scramble, wave interference, static snow, CRT corruption, horizontal hold,
vertical hold, data bend, edge corruption, and a layered Glitch Fusion mode.

Use the demo-level **Glitch Module Enabled** toggle to bypass the complete
module. Select `/project1/imagefx_demo/glitch_fusion` to choose **Style** and
adjust **Effect Mix**, **Glitch Intensity**, **Glitch Speed**, block size, slice
density, displacement, jitter, smear, RGB split, digital noise, dropout,
scanlines, tracking, compression, color shift, color levels, edge corruption,
and seed. **Auto Time**, **Time Scale**, and **Manual Time** support live or
deterministic animation. The module preserves source alpha and returns the
original input when disabled or when Effect Mix is zero.

Glitch Fusion sits after Ink Flow and Random Particles, but before Color
Adjustment, Motion Studio, and the eight-slot rack. This lets it corrupt the
original image, either particle render, or their combined result; the color
module can grade that result and Motion Studio can animate it before **Apply
Video Effects** determines whether the rack also processes it.

### Color adjustment

The reusable `ColorAdjustment.tox` module provides one bounded GPU pass for
technical correction and creative color styling. Select
`/project1/imagefx_demo/color_adjustment`, then use:

- **Color Adjustment** for whole-module bypass, dry/wet mix, and RGB inversion;
- **Primary** for exposure, global offset, brightness, contrast, contrast
  pivot, saturation, vibrance, and hue;
- **White Balance** for temperature and green/magenta tint;
- **Tonal Range** for input black/white, gamma, per-channel RGB lift and gain,
  shadows, midtones, highlights, blacks, whites, shadow toe, and highlight
  shoulder;
- **Color Balance** for independent shadow, midtone, and highlight RGB balance
  with optional luminance preservation;
- **Detail** for clarity and dehaze;
- **Creative Color** for monochrome, sepia, posterization, fade, solarization,
  and soft thresholding;
- **Duotone** for independent shadow/highlight colors and blend amount; and
- **Color Overlay** for an RGBA overlay with Normal, Multiply, Screen, Overlay,
  Soft Light, Hard Light, Color, Difference, Darken, Lighten, Color Dodge,
  Color Burn, Linear Dodge, Linear Burn, Exclusion, and Luminosity blend modes;
  and
- **Film** for monochrome or colored grain plus adjustable vignette amount,
  midpoint, feather, and roundness.

All controls load neutral except the stored overlay color/amount, which are
inactive until **Color Overlay Enabled** is on. Source alpha is preserved. Use
the demo-level **Color Adjustment Enabled** toggle to bypass the whole module;
**Adjustment Mix** at zero is also an exact dry path. The duotone and overlay
color alpha sliders contribute to their respective blends instead of acting as
unused storage. The module remains active whether or not the separate
eight-slot rack is enabled.

### Motion Studio

The reusable `MotionStudio.tox` module supplies 40 bounded GPU motion styles:
pan, diagonal pan, drift, orbit, figure eight, bounce, pendulum, swing, shake,
handheld, jitter, float, breathe, zoom pulse, infinite zoom, dolly zoom,
rotate, spin pulse, spiral, vortex, twist, horizontal wave, vertical wave,
radial wave, ripple, liquid, wobble, slither, flow field, heat haze, parallax,
perspective sway, rolling shutter, whip pan, stop motion, step jump, conveyor,
tunnel, kaleidoscope motion, and elastic motion.

Use the demo-level **Motion Module Enabled** toggle for an exact whole-stage
bypass, then select `/project1/imagefx_demo/motion_studio`. Its **Motion** page
provides style, dry/wet mix, amount, speed, phase, direction, center, zoom,
rotation, frequency, warp, randomness, seed, kaleidoscope segments, and
stepped-motion controls. Choose Linear, Sine, Smooth, Smoother, Bounce, or
Elastic easing and Hold, Repeat, Mirror, or Transparent edge handling. **Auto
Time**, **Time Scale**, and **Manual Time** support live animation and
repeatable still-frame tuning.

Optional motion trails use a fixed maximum of five samples in the same GLSL
pass. Keep **Trail Amount** at zero or **Trail Samples** at one for the lowest
cost; increase them only when the target resolution, GPU, and frame-time budget
have been qualified. Disabled, zero mix, and zero amount return the upstream
RGBA image unchanged.

### Reference-video recreations

Three independent GPU modules recreate the supplied July 22 reference videos.
They are disabled by default, preserve input resolution, support automatic or
deterministic manual time, and provide both master bypass and dry/wet mix:

- `ReferenceParticleField.tox` recreates
  `ScreenRecording_07-22-2026 16-57-40_1.mov` as a luminous chromatic
  point-cloud field. Adjust up to 500 particle columns, point size and shape,
  luminance distribution, flow, turbulence, depth, shimmer, scatter, opacity,
  background replacement, four palettes, custom gradient colors, and seed.
  Enable **Chromatic Particle Field Enabled**, then select
  `/project1/imagefx_demo/reference_particle_field`.
- `CalligraphicShadow.tox` recreates
  `ScreenRecording_07-22-2026 16-56-53_1.mov` as a moving subject with a long
  minimal black-ink gesture behind it. Adjust dark/light/alpha extraction,
  threshold, paper replacement, source visibility, shadow direction, stretch,
  curl, turbulence, up to eight trail samples, diffusion, dry brush, splatter,
  palette, and seed. Its independent **Particle Shadow** layer can continuously
  replace the solid ink gesture with seeded flowing grains. Adjust replacement
  amount, density, pixel size, softness, opacity, reversible speed, random
  movement, directional flow, spread, highlight, and RGBA particle color;
  **Particle Shadow Amount = 0** preserves the original solid shadow, while
  `1` fully particleizes it. With positive speed, positive **Particle Flow**
  follows the shadow's X/Y direction; negative flow reverses it. **Particle
  Speed = 0** freezes the grain motion (the underlying ink still follows its
  own Speed). Density, opacity, or particle-color alpha at zero hides the
  grains. Spread softens their distribution inside the extracted shadow;
  it does not fill an empty background. The optional trail-aware glitter layer remains a
  separate surface accent with adjustable granular density, grain size,
  threshold/softness, shimmer, independent drift speed, spread, star
  highlights, intensity, and tint; **Glitter Amount = 0** is an exact bypass.
  For transparent PNGs (or video with an alpha channel), turn on **Subject →
  Transparent Background** and select **Subject Mask → Source Alpha** to use
  the entire cutout. The source, ink trails, particles, and glitter then retain
  transparency for layering; paper replacement/color are ignored in this mode.
  Set **Subject Visibility = 0** for a shadow-only layer. Dark/Light Luminance
  masking can still limit which visible parts cast trails, and hidden RGB in
  fully transparent pixels never casts a shadow. The option defaults to Off
  so existing cues keep their original appearance. A black TOP viewer can be
  transparent: check its alpha channel or composite over another image. When
  using **Source Media → Fit / Letterbox**, set **Letterbox Color / Alpha → A**
  to `0` too, otherwise the input's added letterbox bars remain opaque.
  Use **Light Luminance** subject masking for bright particles, glitter, or
  light-painted streaks on dark footage, and **Dark Luminance** for dark
  silhouettes on pale backgrounds. Enable **Calligraphic Shadow Enabled**, then select
  `/project1/imagefx_demo/calligraphic_shadow`. The module's **Enabled** switch
  and the parent's **Calligraphic Shadow Enabled** switch are linked in both
  directions. Either switch controls the same state, including in recalled
  look drafts and the two composition branches. Capture/Update Look records
  that state; it does not change other previously saved cues automatically.
- `InkOrbitCanvas.tox` recreates
  `ScreenRecording_07-22-2026 15-38-39_1.mov` as a generative monochrome wet-ink
  floor canvas. Adjust one to twelve rings, zero to twenty-four droplets, orbit
  and flow speed, scale, center, perspective, irregularity, swirl, stretch,
  diffusion, dry brush, splatter, wet shadow, source influence/visibility,
  paper and ink colors, and seed. Enable **Ink Orbit Canvas Enabled**, then
  select `/project1/imagefx_demo/ink_orbit_canvas`.

The demo chains these modules in the order listed before Ink Flow Fusion. Turn
on only one for its closest reference look, or combine them intentionally. At
4K, reduce particle density, calligraphic trail samples, and ink ring/droplet
counts first if frame time exceeds the show budget.

### Layer Composite (images/videos and foreground flicker)

Enable **Layer Composite Enabled** on `/project1/imagefx_demo`, then select
`layer_composite`. The **Images** page has separate backdrop and top image/video file
pickers and independent **Source** menus: Auto, Effects Result (Input 1),
Second TOP Input, Image / Video File, or Transparent. It now defaults to the
end of the effects chain, before Final Crop. Use **Top Source = Effects Result**
to put the upstream visual above your backdrop. Grade only the top image using tint, hue, saturation, contrast,
brightness, exposure, inversion and opacity. Position/scale/rotate it, and
optionally enable regular, soft-pulse or seeded-random flicker. Flicker defaults
off. **Preview This Layer** shows this stage's composite; read-only
status fields identify bypassed or missing media. Both layers accept videos with
independent play/pause, loop, speed/reverse, start/seek, restart and reload controls.
Manual Time (or the show clock) can drive both layers together. Layer videos are
visual-only; use show-control audio for sound. Both paths and artistic settings
are captured into show looks.
See the [Layer Composite guide](docs/layer-composite.md) for fitting, alpha,
flicker behavior, cue timing and photosensitivity precautions.

### Flexible workflow and final crop

On `/project1/imagefx_demo`, open **Workflow**, choose **Select Stage to Move**,
then use **Move Earlier / Later / First / Last**. All 16 stages can be reordered,
including the eight-slot rack, Layer Composite, and Final Crop. Settings are
retained; **Reset Default Order** resets only the order. The rack's existing
slot Up/Down buttons independently reorder its eight effects. **Current Order**
shows the complete sequence. Capture Look stores this order per show cue.

Enable **Final Crop Enabled**, select `final_crop`, and choose a ratio preset
(16:9, 9:16, square, 4:3, 3:4, 21:9, 4:5, 5:4, 3:2, 2:3, source, or custom),
or use **Free / Manual** and the four percentage trims. Anchor X/Y positions
the aspect crop within those trims. **Crop to Size** changes output dimensions;
**Mask Outside** and **Fit Crop** keep the input canvas with transparent unused
regions. Final Crop defaults last but can move earlier too. See the
[workflow and crop guide](docs/workflow-and-crop.md).

Projection fits the **finished cropped look** onto the delivery canvas before
splitting a panorama. It does not stretch the crop back to the full width.
The cropped aspect ratio stays intact, centered with blank unused areas, in
direct outputs, the 2×2 wall and panoramic/channel exports. Canvas Media Fit
still controls source media before effects, not the framing after Final Crop.

### Ink Dream Flow

`InkDreamFlow.tox` combines dreamy random liquid marbling with flowing pigment
particles, indigo washes, bleeding edges and warm Xuan paper. Separate switches,
RGBA colors, composition, motion, granulation and paper controls are adjustable.
Enable **Ink Dream Flow Enabled** on `/project1/imagefx_demo`, then select
`ink_dream_flow`. For its pure look, disable other modules and **Apply Video Effects**.
Its **Glitter**, **Glitter Motion** and **Glitter Highlights** pages add an optional
layer of adjustable sparkle on deep ink, wash, pigment particles, or all three.
Turn **Glitter Enabled** on, then adjust amount, density, pixel size, softness,
brightness, RGBA tint, surface threshold/spread, independent drift/shimmer,
random seed, stars and glow. Glitter starts off and is captured in show looks.
**Static Glitter** and **Static Highlights** add a separate Calligraphic-Shadow-style
fine-grain layer with no drift. Adjust its own amount, density, pixel
radius, softness, brightness, RGBA tint, surface, threshold/spread, seed, stars
and glow. **Static Shimmer** adds optional brightness twinkle: amount,
speed/reverse, sharpness, minimum brightness and phase variation. The grains
remain fixed; shimmer amount defaults to zero. Both glitter layers can run
together and start off.
Use **Background → Input Image / Paper** for your own scenic image or paper;
reference artwork is not bundled. Show Control's **Capture Look** includes it.
See the [controls and starting looks](docs/ink-dream-flow.md).

### Ink Brush Flow

`InkBrushFlow.tox` now prioritizes the soft, luminous particle currents in the
supplied reference video's right panel. Smooth currents, curling/converging
particle wisps and dark cavities replace hard cell outlines and dry hatching.
It inherits
**every Ink Dream Flow parameter**, including both glitter layers, and adds
**Brush Currents**: current amount/scale/width, wispy streak length, fine particles,
curl, contrast, core glow and haze. It uses pale blue-white on deep navy by default;
all four palette colors and transparent/input backgrounds remain adjustable.
Ink-brush styling is optional; the module name and cue targets remain compatible.
Enable **Ink Brush Flow Enabled** on `/project1/imagefx_demo`, then select
`ink_brush_flow`. Turn off other modules and **Apply Video Effects** for its pure
look. See [Ink Brush Flow](docs/ink-brush-flow.md) for settings, cue targets and limitations.

### Ink Radial Flow

`InkRadialFlow.tox` is a separate center-radiating version of Ink Brush Flow:
soft expanding liquid rings, organic spiral currents and fine particle wisps.
It keeps **every Ink Brush Flow control and range**, including animated glitter,
static glitter and all five static shimmer controls. Its warm coral/magenta,
pale-cyan and gold defaults are inspired by the supplied central-vortex image;
the reference image and its figures are not embedded or redistributed.
Enable **Ink Radial Flow Enabled** on `/project1/imagefx_demo`, then select
`ink_radial_flow`. Turn off other modules and **Apply Video Effects** for the pure
look. **Composition Center** positions the center; **Radial Flow** adds enable,
radial/brush blend, ring frequency, outward speed/inward reverse, spiral and
organic wandering. **Radial Light** adds opening radius, central light,
palette atmosphere and outer fade. It has 169 writable values plus a feedback reset pulse; show looks
capture eligible effect controls, with timing managed by the cue clock.
Both glitter layers default off. Turning radial mode off, or its
blend to zero, gives the inherited brush renderer with the selected palette.
See [Ink Radial Flow](docs/ink-radial-flow.md) for controls and cue targets.

The **2026-10-04 Workflow/Crop recheck** passed all 18 live validators after a
fresh reopen, all 237 portable tests (4 expected Windows symlink skips), 39 real
rack-event checks and 6 real workflow/crop-button checks. The checks cover all
14 stage positions, settings retention, cue order/crop capture, Layer Composite's
40 writable values, Final Crop's 11 writable values, and decoded image/video
playback. [Validation details](docs/control-validation.md) record the scope;
physical projector/audio outputs were not armed during testing.

The **2026-10-02 Ink Radial Flow recheck** passed all 16 live validators after
reopening the saved TOE in TouchDesigner 2025.32820. All 130 writable Radial
values passed 684 checks: rendered response/range endpoints, inherited glitter
and stationary shimmer, exact off/zero brush fallback, outward/inward phase
direction, clock freeze/replay, transparent alpha and 1080p/4K dimensions.
Show checks verified every eligible captured value, radial speed interpolation,
pause/resume and glitter cues. Render comparisons also matched the previous
Dream and Brush components exactly. These are native parameter/callback and
pixel tests, not a sustained multi-projector frame-rate certification.

The follow-up full-control check also passed 39 actual deferred rack event checks,
successful browser creation, decoded PNG compositing, 18 layer-video transport
checks and 9 show-media playback checks. See the
[current control validation record](docs/control-validation.md) for coverage,
reproduction instructions and hardware-testing limits.

### Eight-slot rack

1. Open `/project1/imagefx_demo` after a successful native build.
2. Leave **Output → Follow Show Canvas Resolution / Fit** on to match Show Control automatically, or turn it off and choose **HD 1920 x 1080**, **4K UHD 3840 x 2160**, or **Custom**.
3. Select `imagefx_demo` → **Source Media** and choose **Image / Video File**. Auto uses the file when one is selected and the test pattern otherwise. Show Control's **Canvas Media Fit** controls fitting while Follow Show Canvas is on (Auto crops panoramas without stretching); otherwise use Source Media's Fit / Letterbox, Fill / Crop, or Stretch. Play/pause, loop, speed/reverse, seek, restart and reload are on the same page. Keep `source_image` in place: no rewiring or workflow reset is needed. See the [Source Media guide](docs/source-media.md). Cue playback still uses the cue's own media and timing.
4. Keep your source connected to `fixture_image_b` if you want its derived clean/alternate image, or replace rack input 1 with a different TOP for transitions, composites, and Difference Key.
5. On `imagefx_demo`, enable the stages you want: Layer Composite, Two-Image Composition, the three reference modules, Ink Dream Flow, Ink Brush Flow, Ink Radial Flow, Ink Flow, Random Particles, Glitch, Color Adjustment, Color Switch, Motion Studio, and **Apply Video Effects**.
6. Select the corresponding child module to edit its custom parameters. Use `ink_dream_flow` for marbling, `ink_brush_flow` for curling particle currents, `ink_radial_flow` for center radiation, or `fx_rack` and its **Rack** custom page to choose up to eight additional effects.
7. Adjust slot enable, mix, order, bypass, reset, and modulation. Leave **Auto Time** enabled for timeline-driven, particle, and feedback motion.
8. View `out1_image`, then export/import validated JSON rack presets if needed.

The canonical demo supplies deterministic fixtures to all six auxiliary rack inputs so every package can be auditioned immediately. In a production network, replace those fixtures with the required media: a second image/clean plate, displacement, depth, normal, flow, or mask TOP. Color-correction and transform packages use neutral defaults by design; open the loaded `slot1` through `slot8` component and adjust its custom effect parameters to see and tune the operation.

Presets capture exact package versions, slot order, enable/mix state, modulation, manual time, and eligible effect parameters. They do not install packages, approve updates, or replace a production project lock.

### Complete live validation suite

The **2026-11-18 saved-TOE recheck** passed all **30 blocking groups / 6,659
checks**, **17 real-frame groups / 601 checks**, and **938 portable tests**.
It covered sliders, switches, menus, reset buttons and native event delivery,
including GO after saving Cue Notes and opening the running-cue editor from
the next armed row. Physical camera, audio and projector actions remain
separate rehearsal checks. See the [current validation record](docs/control-validation.md)
for details and live-recording limitations.

The previous Puppet feedback fix keeps the current picture on a held
opening/seek frame while history initializes, avoiding intermittent
dimming on GO / Go Back. Main and independent A/B puppets use the same fix;
normal pause/resume retains existing trails.

Run every live project, resolution, rack, module, and all-effect check from one
TouchDesigner Textport command. Use only a disposable development harness:

```python
script = r"C:/absolute/path/to/td-imagefx-library/touchdesigner/scripts/validate_live_suite.py"
scope = dict(globals())
scope.update({"__file__": script, "__name__": "__main__"})
exec(compile(open(script, encoding="utf-8").read(), script, "exec"), scope)
```

Copying `globals()` is required because rendered-pixel QA uses
TouchDesigner-provided objects including `op`, `app`, `root`, `textDAT`, and
`glslTOP`. The runner executes all 30 blocking validator groups, including
cue interpolation, Output Mode, Projector Review, projection mapping, every mapping reset and
custom polygon masks and Go Back/blackout navigation. It continues long
enough to report every failure, writes the ignored
`build/envoy-validation/live-suite.json` summary plus each validator's normal
report, and never saves the project. Each successful dispatch records the validator
source hash and elapsed time; failures retain their diagnostic error in the
summary, and a false check cannot be masked by an inconsistent overall success flag.
A complete run can take several minutes. The motion-control group checks the
complete Dance Forces and Dance Puppet inventories, limits, menu values and
callback wiring. Camera, analysis and external-viewer buttons are wiring-only
in that sweep; separate real-frame tests cover prepared-media playback.
Each mutating validator restores its parameters, rack preset, routing,
resolution, source time, and timeline state in its own `finally` block.
The blocking runner refuses active or paused cues, unfinished look drafts,
enabled audio, released show/wall blackouts, open physical-output windows,
active exports, an active **Warm Up Entire Show** pass and overlapping
real-frame audits **before changing anything**.
Stop All, finish or cancel the draft/export, close outputs, enable both blackouts
and disarm audio first. It never closes an operator's window or cancels a job
just to make a test proceed.

To test **Warm Up Entire Show** itself, run this separately in the Textport
of a freshly opened, disarmed test copy with the timeline playing:

```python
import runpy
audit = runpy.run_path(r"C:/absolute/path/to/td-imagefx-library/touchdesigner/scripts/validate_show_warmup.py")
audit["start"]()
```

Wait for `Warm-Up: True` and check the new `build/show-warmup/validation.json`
before another audit. The test deliberately includes a missing movie: that
row should report **ERROR** and the next panoramic cue should still render.

For the separate readiness, cue preload and wall recording controls, load
`touchdesigner/scripts/validate_show_readiness.py` into a temporary Text DAT and
call its module's `start(repo_root)` in the disposable session. This separate
real-frame regression checks slider endpoints/defaults, every target-FPS menu
choice, cue warm-up and wall recording. It uses isolated Show Control **and**
Wall Output copies, verifies calibration pixels, and preserves the original
wall's values and bindings. Decode the resulting clips independently; a
successful encoder status alone does not prove the intended picture was sent.
Reports and recordings stay local under `build/show-readiness/`.
See the [latest control recheck](docs/control-validation.md) for results and
the physical-camera/audio/projector checks that still require rehearsal.

The dedicated `validate_control_surface.py` pass exercises all 45 visible pulse
buttons and all 42 rack value controls. It checks the library, updater, browser,
global rack, and every per-slot callback, including preset round trips and
slot reordering, then restores the original state. It verifies that callback
DATs are active and tests browser Create with both a missing target and a valid
temporary target, including the created component's output. During the blocking
Textport run it calls each verified Parameter Execute DAT's `onPulse` handler
synchronously, avoiding a false failure caused by pulse events waiting for the
next frame. The package sweep also
exercises all 14 effect-level **Reset** pulse buttons. Together with the
rendered-pixel module and all-effect sweeps, this exercises numeric endpoints,
toggles, menus and pulse routes. Context-dependent controls still need sensible
media and enabled effects; these checks do not test every parameter combination.

After that blocking suite, run the consolidated **real-frame audit**. It runs
17 additional groups in sequence: native rack events, workflow/crop events,
wall buttons, decoded layer images, layer video transports, show playback and
the off-air Look Editor, and Color Switch / Two-Image Composition media and cue
checks, Source Media file decoding and video transport, and the Output Mode
and Projection Mapping native button events. It also checks 1080p custom ink
Recall/GO/crossfade pixels, saved animation phases and continuous speed, and
live-draft projection routing, cue notes and blackout boundaries. Continue/Follow
tests cover busy-crossfade waiting, duration/post-wait/pre-wait timing,
pause/resume, cancellation and rendered images.
It also verifies moving particle positions and GPU feedback history in all three
flow modules, plus in-place **Edit Running Cue** changes, Update/Cancel, ongoing
video/audio-reader transport, and safe draft retention when that cue ends.
Stop All, finish/cancel any look draft, enable both
blackouts and keep audio disarmed. Do not edit or save the TOE while it runs.

The blocking suite generates its PNG fixtures. For the video checks, generate
a local three-second, 30-fps test movie with stereo audio once (requires FFmpeg
on your PATH; run in a normal terminal from the repository root):

```console
ffmpeg -n -f lavfi -i testsrc2=size=320x180:rate=30 -f lavfi -i sine=frequency=440:sample_rate=48000 -t 3 -c:v libx264 -pix_fmt yuv420p -c:a aac -ac 2 build/envoy-validation/show-av-fixture.mp4
```

Then run in the TouchDesigner Textport:

```python
script = r"C:/absolute/path/to/td-imagefx-library/touchdesigner/scripts/validate_deferred_controls.py"
scope = dict(globals(), __file__=script, __name__="__main__")
exec(compile(open(script, encoding="utf-8").read(), script, "exec"), scope)
```

It returns immediately. Wait for **`[deferred-controls] PASS`** and inspect
`build/envoy-validation/deferred-controls.json`. It rejects stale report files,
records validator source hashes, and stops if any check or state restoration
fails. It uses only generated fixtures; no private media is needed or uploaded.
Missing fixtures fail before changes begin. A timeout is not a pass: reopen the
disposable session without saving before another run. The commands below remain
available for diagnosing individual event checks.

After the two suites, the focused maintenance regressions cover the newer cue
and review paths. Run them sequentially in the same stopped, disarmed disposable
session, never while a show is playing:

| Validator in `touchdesigner/scripts/` | Coverage |
| --- | --- |
| `validate_cue_projection.py` | Cue destination selectors, legacy cues and routing priority |
| `validate_cue_highlight.py` | Automatic PREP → READY → WAIT, GO reusing the warmed deck, cue and note row colors, selection, fades, hold, paging and Stop |
| `validate_cue_routing_frames.py` | Native cache invalidation and GO across playback tracks, projector pairs and panoramas |
| `validate_panoramic_crop.py` | Finished Final Crop pixels through recall, live editing, GO, projector slices, wall packing and export fitting |
| `validate_layer_preview.py` | Independent A/B enable buttons, grading and live-edit preview pixels |
| `validate_puppet_cue_start.py` | Opening frame, in-point, speed, pause/resume and Go Back in main/A/B layers |
| `validate_show_file_limits.py` | Generated show larger than 8 MiB, safe load/save and backup round trip |
| `validate_projection_export.py` | Actual synchronized projector-channel movies and panorama slices |
| `validate_review_recording.py` | Review quality presets, full-size H.265 recording, early stop and view-change guard |
| `validate_live_recording_cadence.py` | Off-air moving wall/review 30/60 FPS benchmark, encoder quality and drop timing |
| `validate_show_review_export.py` | Cue/draft/flow exports, aspect preservation and full-resolution review color order |
| `validate_show_readiness.py` | Both preload switches and defaults, read-only Visual Standby, pre-show controls, performance sampling and wall warm-up/recording |
| `validate_show_warmup.py` | Cancel/restart, standby preservation, silent movie, missing media recovery and 5760 × 1080 panorama pixels |

The puppet clock test defaults to the generated AV fixture above, not private
character movies; explicit prepared files can be supplied for a separate artistic
rehearsal. The large-show test generates its own look data. An existing external
show file is checked for preservation, but these QA scripts do not require one.
Actual recordings must also be decoded and checked; a successful encoder status
does not prove correct dimensions, colors, smooth playback or audio.

The crop regression exposes `start(reproduce=False)` and runs on the installed
TOE without patching its initial compositor. Use `reproduce=True` only when
deliberately demonstrating the old stretching bug on an older disposable TOE.
It keeps fixed delivery dimensions, checks proportional fitting against an
independent reference and preserves the original cues/private show JSON.

The cue-highlight regression exposes `start(inspect=False)` and uses synthetic
off-air cues, preserving the original cue document and private show file. The
default run removes its sandbox automatically. For visual inspection only, use
`inspect=True`, close the QA viewer when finished, then call the returned
check object's `close_inspection()` method to remove its network.

For an additional check of actual event delivery, run this separately after
the blocking suite has finished:

```python
script = r"C:/absolute/path/to/td-imagefx-library/touchdesigner/scripts/validate_control_surface.py"
scope = dict(globals(), __file__=script, __name__="_control_events")
exec(compile(open(script, encoding="utf-8").read(), script, "exec"), scope)
scope["validate_deferred"]()
```

This changes all eight effect menus and both tested mix values, pulses each
slot's bypass button twice, and exercises global bypass, enable and preset
export through TouchDesigner's event loop. It returns immediately, restores the
rack when complete, and writes `build/envoy-validation/control-events.json`.
Wait for its PASS/FAIL message before starting another validator or editing the
rack. It does not call callback handlers directly and never saves the project.

To test the five Workflow order buttons and Final Crop's reset through real
frame-delayed events, run this after the rack event check has completed:

```python
script = r"C:/absolute/path/to/td-imagefx-library/touchdesigner/scripts/validate_workflow.py"
scope = dict(globals(), __file__=script, __name__="_workflow_events")
exec(compile(open(script, encoding="utf-8").read(), script, "exec"), scope)
scope["validate_deferred"]()
```

Its six checks run in a temporary demo copy and write
`build/envoy-validation/workflow-deferred.json`. Wait for its completion message
before running further live checks; do not save the project while testing.

The reference-module validator also compares its test inventory with the actual
native controls, so an untested new slider, menu, or toggle fails coverage.
Calligraphic Shadow has additional rendered-pixel checks for positive/reverse
particle flow, exact zero-amount bypass, zero density/opacity/color alpha,
frozen motion, every particle control's actual minimum and maximum, and empty
background preservation at maximum particle spread and extreme glitter settings.
These tests qualify the recorded fixtures and environment, not every possible
combination of values, input media, GPU, or production resolution.

The **2026-09-29 Layer Composite recheck** passed all 14 validators after a fresh load of the rebuilt
canonical project in TouchDesigner 2025.32820. The 96-package sweep covered
511 numeric controls, 116 toggles and 14 reset pulses; the control-surface pass
covered 45 buttons and 42 rack values. Ink Dream Flow additionally passed all
59 writable controls, actual range endpoints, bypass/alpha/seek checks and
1080p/4K rendering. Show-cue tests verified captured looks, enable routing and
parameter animation. Layer Composite passed all 38 writable values, five pulse
dispatch checks, relative viewer routing, media status evaluation, range
endpoints, foreground-only inversion, fit modes, flicker and HD/4K dimensions.
Separate real-frame checks verified decoded transparent PNG color/alpha, waiting
for both layer images before GO, and opacity parameter-cue pixels. Additional
video tests covered two decoded videos, independent per-layer play/pause,
zero-speed holds, start-time seeking while paused, reverse, restart/reload,
loop repetition, end holding, still/video mixing and missing-file status. These are native parameter/callback and rendered-pixel
tests, not a claim that every GUI widget was manually clicked. Audience display
windows and audible playback were not armed during validation.

The **2026-10-02 Ink Dream Flow glitter validation** covers all 85 writable
module values, including 26 new glitter values. It checks every control's pixel
response and range endpoints, exact off/zero bypass, selected ink/wash/particle
surface switches, independent drift and shimmer clocks, repeatable seeking,
transparent output, and 1080p/4K rendering. Show tests verify glitter capture,
parameter-cue interpolation and resetting older looks on reused decks. A private
render comparison also confirmed that glitter off matches the previously
published Ink Dream Flow component exactly.

The **2026-10-02 static glitter and Ink Brush Flow recheck** passed all 15
validators after reopening the saved TOE. Dream's 105 writable values passed
554 checks; Brush's 113 writable values passed 592 checks. Coverage includes
isolated surface selections, exact off/zero bypass, independent animated/static
glitter, static time invariance, transparent alpha, every range endpoint and
1080p/4K rendering. Show checks passed both modules' captured static-glitter
values, cue interpolation and older-look reset. With both glitter layers off,
Dream still matches the previously published renderer exactly. Hardware display
windows and audio audition were not enabled.

The **2026-10-02 reference-current and static-shimmer recheck** passed all 15
live validators after loading the rebuilt canonical TOE. It covers Dream's
110 writable values (583 checks) and Brush's 120 writable values (631 checks).
The replacement current renderer has no hard cellular seams and defaults to
soft blue-white wisps on deep navy, with core glow and haze controls. Both
modules now have five independent static-shimmer values; tests verify pixel
response, stationary support within float precision, zero-speed freeze and
repeatable seeking. Show tests also exercise shimmer under cue pause/resume.
Static shimmer defaults to zero; a native comparison confirmed an exact pixel
match with the previous still glitter. The original glitter-off Dream look also
remains unchanged. This validates the tested fixtures, not every possible cue
chain or sustained multi-projector frame rate; hardware outputs remained disarmed.

For the exact selection-callback regression check, run
`touchdesigner/scripts/validate_rack_selection.py` in the development harness.
It snapshots the complete rack preset, changes every `Slot1effect` through
`Slot8effect` menu to a known alternative package, verifies that the loaded
component and stored package changed, restores each original selection, and
finally imports the snapshot again. The script reports to the ignored
`build/envoy-validation/rack-selection.json` file and never saves the project.
The read-only `validate_live_project.py` audit also checks that every current
menu selection matches its loaded slot package and that the relocated Parameter
Execute DAT targets its owning rack.

For the complete effect-control regression check, run
`touchdesigner/scripts/validate_all_effect_parameters.py` in a disposable
development harness. It loads every latest package into rack slot 1, sweeps
all 511 numeric controls (502 manifest components plus nine per-effect **Time
Scale** controls), all 116 toggles, rack mix, and effective time against
rendered pixels at 320 x 180, exercises all 14 effect-level **Reset** pulse
buttons, validates range/clamp metadata and finite output, and writes the ignored
`build/envoy-validation/all-effect-parameters.json` report. It restores the
full rack preset, demo routing, resolution, source time, and timeline state in
a `finally` block and never saves the project.

Inside loaded `slot1` through `slot8` components, **Enable** is editable and
bidirectionally bound to its rack **Slot Enable**. **Mix**, **Effective Time**,
and package-status fields remain read-only because the rack owns them. Adjust
Mix on `fx_rack`; per-effect **Time Scale** remains editable and multiplies
the rack's global time. This locking prevents rack-driven values from looking
like malfunctioning local sliders.

`touchdesigner/scripts/validate_module_bindings.py` audits installed links
before making any test changes, then checks both toggle directions, independent
module states, cue capture/recall, workflow reordering, rack preset/slot reloads,
and master-bypass pixels on disposable copies. It restores no defaults and
does not save or edit the operator's cues. Its report is written to the ignored
`build/envoy-validation/module-toggle-bindings.json`.

### Searchable browser

Open `/project1/td_imagefx/core/fx_browser`. Search is case-insensitive across catalog metadata. Filter by category, channel, model, capability, tags, favorites, or whether the required auxiliary inputs are currently available; then sort by name, category, or relative GPU cost. Review the selected effect's preview and diagnostics before creating it in an explicit target COMP.

### Individual components

Versioned effect components live under `packages/<package-id>/<version>/tox/`. Reusable core components, including `InkFlowFusion.tox`, `ParticleRandomMove.tox`, `GlitchFusion.tox`, `ColorAdjustment.tox`, `MotionStudio.tox`, `ReferenceParticleField.tox`, `CalligraphicShadow.tox`, `InkOrbitCanvas.tox`, `InkDreamFlow.tox`, `InkBrushFlow.tox`, `InkRadialFlow.tox`, and `LayerComposite.tox`, are generated under `touchdesigner/core/`. When importing one into another show, set **Library Root** to this checkout or a verified installed-package root.

## Author and validate effects

Create a non-overwriting package scaffold:

```console
python tools/new_effect.py chromatic-smear "Chromatic Smear" stylize --model single_pass --gpu-cost medium
python tools/new_effect.py echo-lite "Echo Lite" temporal --model temporal --capability history --history-frames 1
```

The scaffolder emits the richer v0.3 image, determinism, temporal, provenance, and processing fields where applicable. Edit the manifest and shader sources, run `touchdesigner/scripts/build_project.py` inside TouchDesigner, inspect `build/touchdesigner-build-report.json`, then regenerate derived documentation:

```console
python tools/record_native_validation.py
python tools/build_gallery.py
python tools/check_gallery.py --update
python tools/benchmark_report.py
python tools/verify_repository.py
```

Only use `check_gallery.py --update` after visually approving every changed preview. Benchmark values are hardware-specific measurements, not universal performance promises.

Stateful gallery images use deterministic state-shader iteration from controlled reset/prior-frame fixtures for reproducible review; shipped effects reset from black and use live Feedback TOP history, so validate timing-sensitive behavior in TouchDesigner as well as comparing PNGs.

## Release preparation

Stage a release candidate with deterministic package ZIPs, a validated feed, release provenance, and `SHA256SUMS`:

```console
python tools/package_release.py --release-tag v0.3.0
```

Release construction is transactional: it validates the complete immutable package set, stages only the latest 96 versions, pins manifest links to the exact release tag, rejects unsafe paths/symlinks and malformed identifiers, and exposes no partial output when a build fails. With `--verify-source-binding`, release-affecting package, legal, runtime, and packager inputs must also be clean, so uncommitted bytes cannot be attributed to a tag. The command does not publish, sign, install, or activate anything. The manual GitHub workflow binds the supplied tag to the selected source revision, checks immutable history against the previous reachable release tag, and prepares and attests artifacts without creating a public release.

The generated `tdimagefx.github.catalog` feed declares the broadest maturity channel present in the release so mixed stable/beta/experimental catalogs remain valid. Each package keeps its own channel, and clients still apply their configured channel when selecting update candidates.

## Automatic update checks

The Update Manager checks only explicitly configured local or HTTPS JSON feeds on a worker thread. It validates bounded JSON without duplicate keys; rejects credentials, queries, fragments, malformed ports, and origin-changing redirects; binds a feed to its exact configured source; enforces channel hierarchy; reconciles duplicate package candidates by project-lock source then configured trust; reports compatibility confidence; compares installed and project-locked versions; records feed digests; safely redacts malformed URLs; and prevents stale checks from overwriting newer status. Verified package staging checks every declared entrypoint, processing pass, changelog, example, and preset before immutable registration.

Checks remain **notification-only**: they never download, install, activate, or execute discovered code. The default first-party source is:

```text
https://raw.githubusercontent.com/wenjunii/td-imagefx-library/main/registry/update-feed.json
```

For an offline checkout, disable `tdimagefx.github.catalog` and enable `tdimagefx.local` in `config/update_sources.json`. The updater does not crawl GitHub, Derivative sites, forums, or the wider web for arbitrary effects, shaders, plugins, or techniques. See the [updater, security, and version-locking policy](docs/updater-security-version-locking.md).

## Verify a checkout

Development is **local-first**. Install the small test dependency once with
Python 3.11 or newer, then use one command before committing:

```console
python -m pip install -r requirements-test.txt
python tools/verify_local.py
```

On Windows, use `py -3.11` in place of `python` if your default Python is older.
The local gate checks published-package history against your cached
`origin/main` and runs `verify_repository.py` once. It does not fetch, install,
upload, push, launch TouchDesigner, or alter your TOE/cues. After dependency
setup it can run offline; pass `--base <existing-local-ref-or-SHA>` to choose a
different known history baseline. It fails clearly if the baseline or NumPy is
missing. Source checks do not replace live GPU/camera/projector rehearsals.

The verifier expects exactly 96 current IDs and 124 immutable manifests. It compiles Python, runs tests, validates manifests and feeds, verifies the recorded hashes of the library `.toe`, all 124 effect `.tox` files, and nineteen core `.tox` files, compares generated gallery/baseline/benchmark coverage with the latest catalog, and prevents version drift. It also cross-checks this README's test and catalog claims, the ImageFX project context, and the live validator's package/build constants against checked source and native records. A failure caused by stale native or generated artifacts is intentional: rebuild and review them rather than weakening the invariant.

GitHub runs **one Ubuntu/Python 3.11 safety job per PR update and `main` push**,
including immutable-history protection. Feature-branch pushes no longer launch
duplicate verification, obsolete runs are canceled, and the unit suite is not
repeated inside a job. The six-way Windows/macOS/Linux and Python 3.11/3.13 matrix
is retained as **Full compatibility (manual)** for release/platform checks.
Release preparation is still manual; security scanning is unchanged. See
[the development and CI policy](CONTRIBUTING.md#low-usage-github-policy).

GitHub is not needed for cue playback or local rendering once required media,
dependencies and models are on the machine. For an offline performance, turn
off **Auto Check** in the Update Manager and use the local-only feed configuration
described above. Keep a tested TOE/show/media backup outside the working checkout;
do not run validation, rebuilds or dependency upgrades during a performance.

## Production rules and limitations

- Never let an update replace a package version referenced by a show.
- Keep project locks with the project and updater cache/state outside the lock.
- Treat shaders, Python, `.tox` files, and compiled plugins as executable content with different risk levels.
- Test alpha, HDR/negative color, aspect ratio, dynamic resolution, reset, and auxiliary-input behavior on representative media.
- Record the TouchDesigner build, OS, GPU, driver, color space, resolution, frame rate, and quality tier used for validation.
- Relative GPU-cost labels and benchmark data are discovery hints only. The recorded driver exposed CPU submission timing and texture memory, but not per-operator GPU execution timing.
- The new v0.3 effects passed the recorded native compile, preview, baseline, and benchmark checks but remain experimental pending production-specific media, edge-case, resolution, color-pipeline, GPU, and driver qualification.
- The updater discovers metadata; it is not a general plugin marketplace or an automatic installer.

## Documentation

- [Architecture](docs/architecture.md)
- [TouchDesigner setup](docs/touchdesigner-setup.md)
- [Embody, Envoy, and TD knowledge integration](docs/embody-envoy-integration.md)
- [Effect authoring contract](docs/effect-authoring-contract.md)
- [Generated effect gallery](docs/gallery.md)
- [Runtime benchmark report](docs/benchmarks.md)
- [Updater, security, and version locking](docs/updater-security-version-locking.md)
- [Roadmap and category coverage](docs/roadmap-and-coverage.md)
- [Official references](docs/official-sources.md)
- [Changelog](CHANGELOG.md)
- [Issue tracker](https://github.com/wenjunii/td-imagefx-library/issues)

## Project status and license

The source tree is versioned as **v0.3.0**. Public contracts continue to use package manifest `schema_version: 1`, effect API `fx_api: "1.0"`, SemVer package versions, and the `stable`, `beta`, and `experimental` channels. The new schema-v1 fields are additive; breaking changes still require an explicit migration path and appropriate version change.

TD ImageFX Library and all 124 bundled package versions are released under the [MIT License](LICENSE). Required attribution for incorporated MIT-compatible code is preserved in [Third-Party Notices](THIRD_PARTY_NOTICES.md). Third-party packages added later retain their own license and attribution metadata; inclusion in this catalog does not relicense external work.

TouchDesigner is a trademark of Derivative Inc. This independent project is not affiliated with or endorsed by Derivative.
