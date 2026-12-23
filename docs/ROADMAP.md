# Roadmap

What terminal-snap deliberately does not do yet, and why. Nothing here is a promise;
it is the honest boundary of the current release. Items marked **cut** were
considered for 1.0 and removed rather than shipped half-working.

## Shipped in 1.1

### Pixel diff (`terminal-snap diff`)

The 1.0 roadmap sketched a *perceptual* diff for 1.1. What shipped is an exact-pixel
comparison instead: both renders are widened to RGBA on the union canvas, the largest
per-channel delta per pixel is thresholded, and the gate fails when the changed share
exceeds `--threshold`. The reason is explained in the README's design decisions — a
perceptual metric needs a calibrated threshold nobody can explain, while exact pixels
give a number a user can check by hand and a highlight image built from the same mask.
An optional perceptual mode (`diff --perceptual`) for comparing renders made on
different machines is the follow-up.

### Gallery page

`gallery --html` now writes a page rather than a contact sheet: search, per-theme
filter chips, a light / dark switch, a lightbox with keyboard navigation, copy-path
buttons, and hero stats. Still one offline file with inline CSS and JS.

## Cut from v1.0

### Animated output (typing animations, animated SVG)

`record` stores a per-line `delay` field and the scene model accepts it, but
nothing consumes it: the renderer produces a single frame. Shipping an animation
format needs a decision about frame timing, file size and how a GIF/APNG of a
terminal is reviewed in a pull request, and a half-finished animation is worse than
none. `delay` is retained in the schema because it documents intent in a scene and
costs nothing.

### Font bundling and downloading

The renderer discovers fonts already installed on the machine. This means a scene
renders differently on Linux (DejaVu Sans Mono) than on macOS (Menlo) than on Windows
(Cascadia Mono). Bundling a font would fix that but adds a multi-megabyte binary to the
repository and a licence to track. The current answer is explicit: `terminal-snap fonts`
shows what was used, and the gallery documents that cross-platform pixel equality is
not claimed.

### Windows console colour detection beyond environment variables

Colour output honours `NO_COLOR`, `FORCE_COLOR` and `isatty()`. The legacy Windows
console (pre-Windows Terminal) needs `SetConsoleMode(ENABLE_VIRTUAL_TERMINAL_PROCESSING)`
to render ANSI at all; v1.1 does not call into Win32 for that. Modern Windows
Terminal, VS Code's terminal and every Unix terminal work already.

### Per-word styling inside a line

A line is one string with one style. You cannot write "the third word is red" without
splitting the line and using an escape sequence. Adding an inline markup syntax was
cut because ANSI escapes already express it, and every markup syntax we designed was
noisier than `\x1b[31m`.

## Next releases

### 1.2 — scene inheritance and variables

```yaml
extends: ../base.yaml
vars:
  version: 1.0.0
lines:
  - out: "installed terminal-snap {{ version }}"
```

Shared theme/padding/chrome blocks across a docs set, plus `{{ var }}` substitution
from the scene, the environment, or `--set key=value`. This is the single most
requested shape for a docs tool and it can be added without touching the renderer.

### 1.3 — perceptual diff mode for cross-machine comparisons

Exact-pixel diff is the right default inside one machine; across machines the font
changes every glyph. `diff --perceptual` would downscale both renders, compare block
averages, and report a similarity score, while the default stays exact. It needs its
own release so the calibration is measured, not guessed.

### 1.4 — WebP and retina conventions

`--format webp` and an `@2x` filename convention so GitHub serves the sharp image on
HiDPI screens. Small, mechanical, and only worth doing once the scene format is stable.

### 1.5 — Ligature aware rendering

Today each character is drawn in its own grid cell, so programming ligatures
(`->`, `!=`, `=>`) appear as separate glyphs. Drawing them requires detecting
ligature runs, letting the font apply them, and keeping the grid honest for selection
boxes. Doable, but it changes the central measurement assumption of the renderer.

## Not planned

- **A web service or hosted image API.** The whole point is offline and committed.
- **A GUI editor.** Scenes are text; a text editor plus `--dry-run` is the workflow.
- **Terminal emulation.** We parse the ANSI that programs emit, not full VT100 state
  (no scrolling regions, no alternate screen buffer). For screenshots of finished
  output that is the right scope.
