# Architecture

terminal-snap is a pipeline of small modules. Each one has one job and can be
tested without the others, which is what keeps a 3,000-line image tool debuggable.

```mermaid
flowchart TD
    subgraph input
        A1[scene.yaml / scene.json]
        A2[command line]
        A3[theme JSON]
    end
    subgraph parse
        B1[yaml_lite.parse_yaml]
        B2[record.capture]
        C1[themes.load_theme]
    end
    subgraph model
        D1[scene.parse_scene]
        D2[Scene + SceneLine]
        E1[ansi.parse_ansi]
        E2[Span + Style]
    end
    subgraph render
        F1[scene.wrap_spans]
        F2[renderer.Renderer]
        F3[fonts.find_font / load_font]
        F4[themes.Theme.resolve]
    end
    subgraph output
        G1[PNG]
        G2[SVG]
        G3[HTML]
        G4[scene YAML]
    end
    A1 --> B1 --> D1
    A2 --> B2 --> D1
    A3 --> C1 --> F4
    D1 --> D2
    D2 --> E1 --> E2
    E2 --> F1 --> F2
    F3 --> F2
    F4 --> F2
    F2 --> G1
    D2 --> G2
    G1 --> G3
    B2 --> G4
```

## Data flow in detail

1. **`yaml_lite.parse_yaml`** returns a `Document` containing both the
   parsed tree and a `dict[(path), line_number]`. The line table is the only reason
   validation errors can say `lines[5].fg` instead of `key 'fg'`.
2. **`scene.parse_scene`** validates the tree against the schema and builds a
   `Scene`. It never raises on the first problem: it collects a `Problem` for
   each one, sorts them by line, and returns them all. The CLI decides the exit code.
3. **`ansi.parse_ansi`** turns one raw line into a tuple of `Span`s. Each
   `Span` is `(text, Style)` where `Style` holds colour references
   (`ColorRef(index)` or `ColorRef(rgb=...)`), not resolved RGB — resolution
   happens later, once the theme is known.
4. **`scene.wrap_spans`** wraps at a cell width, keeping styles intact across the
   break and preferring spaces over hard splits.
5. **`renderer.Renderer`** measures the font advance once, computes geometry, and
   draws each row as runs of same-styled text. Glyph lookups are cached per character.
6. **Exporters** re-use the same model: `scene_to_svg` re-runs the layout and emits
   `<text>` elements; `scene_to_html` inlines the PNG as base64.

## Why the model is split this way

The ANSI layer knows nothing about themes, and the theme layer knows nothing about
text layout. That separation is what lets `terminal-snap validate` check a scene
without loading any font or touching Pillow, and what lets the SVG exporter work on a
machine where the PNG fonts are missing.

## Determinism

Three things would normally break byte-identical output, and each is handled:

| Risk | Handling |
| --- | --- |
| Font rendering differences | The advance width is measured, not assumed; all positions are integer multiples of it. |
| Anti-aliasing jitter | Pillow's rasteriser is deterministic for a given font file and size. |
| Metadata in PNG | `Image.save(..., optimize=True)` with no `pnginfo`, so no timestamps are written. |

What is *not* guaranteed: the same scene on a different machine with a different font
installed will differ, because the font is part of the input. `terminal-snap fonts`
exists so you can see exactly which file was used.

## Pixel diff

`terminal-snap diff old.png new.png` answers one question for CI: did the pixels
move? The comparison is exact-pixel, not perceptual, and it is deterministic:

- Both images are widened to RGBA on the **union** canvas (the larger width and the
  larger height). A pixel that exists in only one image is changed by definition, so
  a size change can never be reported as "no difference".
- For every pixel the per-channel absolute difference is taken and the largest
  channel delta is kept (`ImageChops` + `lighter`, all inside Pillow's C loops).
  A pixel counts as **changed** when that delta is greater than `--tolerance`
  (0-255, default 0: any difference counts).
- `changed_ratio = changed_pixels / total_pixels`, where `total_pixels` is the area
  of the union canvas.
- The gate passes when `changed_ratio <= --threshold` (default 0.0, i.e. only
  byte-identical pixels pass). Exit code 0 = pass, 1 = above threshold, 2 = usage
  error (missing file, unreadable image, out-of-range flag).
- `--out diff.png` writes a highlight image the size of the union canvas: the first
  image at 55% brightness with every changed pixel painted solid red. It is built
  from the same mask that produced the count, so the picture and the number cannot
  disagree.
- `--json` reports `width`, `height`, `same_size`, `total_pixels`, `changed_pixels`,
  `changed_ratio`, `max_delta`, `mean_delta`, `bbox` (`x, y, w, h` of the changed
  region or `null`), `tolerance`, `threshold` and `passed`.

`diff.py` owns the whole computation (`diff_images`, `compare_images`,
`DiffResult`); the CLI only formats it. Nothing in the module knows about scenes,
themes or fonts, so it can compare any two PNGs the tool produced, or any two PNGs
at all.

## Gallery page

`gallery DIR --out OUTDIR --html page.html` renders every scene in `DIR` and writes
one self-contained page that showcases them. The page is a single offline file: all
CSS and JS are inline, every image is a base64 data URI produced by the same run,
and nothing is fetched from the network.

Layout, top to bottom:

1. **Top bar** (sticky): product mark, a search field, one filter chip per theme
   used by the gallery, and a light/dark switch.
2. **Hero**: the command that produced the page and three stats computed from the
   run — scene count, distinct theme count, total PNG bytes.
3. **Card grid**: one card per scene with the rendered PNG, the scene path, a
   "copy path" button, and chips for pixel size, file size, rows and theme (with a
   colour dot taken from the theme's own background).
4. **Lightbox**: clicking a thumbnail opens the image full width with its caption.
5. **Footer**: how to regenerate the page.

Interaction rules:

- Text search and theme chips filter the grid together (AND). Filtering only hides
  cards; the lightbox navigation walks the cards that are currently visible.
- The theme switch toggles `data-theme="light"` on `<html>` and remembers the
  choice in `localStorage` under `ts-theme`; dark is the default and the page is
  styled with CSS custom properties so both palettes share one stylesheet.
- The lightbox closes on Escape, on a backdrop click, or on the close button, and
  moves between visible cards with the arrow keys or the on-image buttons.
- "Copy path" copies the scene path shown on the card, falling back to a temporary
  text area when the async clipboard API is unavailable.
- All user-derived text (scene names, themes, captions) is HTML-escaped in Python
  before it reaches the page; the script only reads `data-*` attributes and stamps
  `textContent`.

The page carries no timestamps and no random ids, so running the same gallery twice
produces byte-identical HTML.

## Boundaries the diff and the gallery page pin down

| Case | Behaviour |
| --- | --- |
| Diff of an image against itself | `changed_pixels = 0`, `changed_ratio = 0.0`, `bbox = null`, exit 0. `--out` still writes the dimmed first image with no highlight. |
| Diff of images with different sizes | Both are placed at the top-left of the union canvas; every pixel outside the overlap is changed, and `same_size` is `false`. The ratio is the real measured share, not a hard-coded 1.0. |
| Diff of images that differ only in alpha | Changed: all four channels take part in the per-pixel maximum. |
| `--tolerance 255` | No channel delta can exceed it, so nothing is ever reported as changed. |
| `--threshold 1.0` | Always passes (the ratio can never exceed 1.0); `--threshold` outside 0-1 or `--tolerance` outside 0-255 is a usage error (exit 2). |
| Diff of a missing or non-PNG file | One-line error naming the file, exit 2; no traceback and no partial `--out` file. |
| Gallery with a scene name containing `&` or quotes | The name is escaped before it is written into markup and into `data-*` attributes. |
| Gallery rendered with JavaScript disabled | Cards and images are already in the DOM; filtering, the lightbox and the theme switch are progressive enhancement only. |
| Gallery with a single scene | Stats read "1 scene" and the grid collapses to one column at narrow widths. |
