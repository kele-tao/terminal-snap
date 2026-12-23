# Gallery

Six scenes, six real renders. Every image here was produced by one command from a
committed scene file — no hand-written HTML, no browser, no post-processing:

```bash
python -m terminal_snap gallery examples --out docs/gallery --html docs/gallery.html
```

| Scene | What it demonstrates | Render |
| --- | --- | --- |
| [examples/pytest.yaml](../examples/pytest.yaml) | A real pytest failure captured with `record`: 256-colour ANSI, red/green diff colouring, box-drawing separators. | ![pytest](gallery/pytest.png) |
| [examples/traceback.yaml](../examples/traceback.yaml) | A real chained Python traceback, plain chrome, Solarized Dark. The elided middle is marked by `… 6 lines omitted …`. | ![traceback](gallery/traceback.png) |
| [examples/ansi.yaml](../examples/ansi.yaml) | Every ANSI feature the renderer supports: attributes, the 16-colour wheel, a 36-swatch 256-colour ramp and truecolor blocks. | ![ansi](gallery/ansi.png) |
| [examples/validate.yaml](../examples/validate.yaml) | Compiler-style validation errors captured from `terminal-snap validate`, with GitHub Dark chrome. | ![validate](gallery/validate.png) |
| [examples/themes.yaml](../examples/themes.yaml) | `terminal-snap themes --palette gruvbox` rendered in the theme it is describing. | ![themes](gallery/themes.png) |
| [examples/fonts.yaml](../examples/fonts.yaml) | Monospace font discovery on the machine that produced this gallery. | ![fonts](gallery/fonts.png) |

## How each scene was made

Three of the six are captured, not authored:

```bash
terminal-snap record --cmd "python -m pytest examples/demo_tests -q --color=yes -p no:asyncio" \
    --out examples/pytest.yaml --title "pytest -q" --theme nord --width 100 --max-lines 20

terminal-snap record --cmd "python examples/boom.py" \
    --out examples/traceback.yaml --title "python examples/boom.py fails" \
    --theme solarized-dark --width 78 --chrome plain --max-lines 20

terminal-snap record --cmd "python -m terminal_snap validate examples/invalid/broken.yaml" \
    --out examples/validate.yaml --title "terminal-snap validate" \
    --theme github-dark --width 88 --chrome windows --max-lines 22
```

The other three (`ansi.yaml`, `themes.yaml`, `fonts.yaml`) are the same
`record` command applied to the tool's own ANSI demo script and its own
`themes` / `fonts` subcommands, so even the demo of the demo is real output.

## Regenerating

```bash
python -m terminal_snap gallery examples --out docs/gallery --html docs/gallery.html
```

That command does three things: it renders each scene to `docs/gallery/<name>.png`,
prints an aligned table of what it wrote, and builds `docs/gallery.html` — the page
shown in the README screenshot.

The PNGs are deterministic: re-running this on the same machine with the same font
and Pillow version reproduces them byte for byte. Font appearance varies by platform —
on Linux the same scenes will pick DejaVu Sans Mono and look slightly different, which
is expected and is why `examples/fonts.yaml` is part of the gallery.

## The gallery page

`docs/gallery.html` is a single offline file: CSS and JavaScript are inline, every
image is a base64 data URI from the same run, and nothing is fetched from the
network. What works in it:

| Control | Behaviour |
| --- | --- |
| Search box (top right) | Filters cards by scene path, scene title and theme name; shows an empty-state line when nothing matches. |
| Theme chips | One chip per theme used by the gallery (with a dot in the theme's own background colour and a scene count); combined with the search box as AND. |
| Light / dark button | Switches the palette through CSS custom properties and remembers the choice in `localStorage` (`ts-theme`). |
| Card thumbnail | Opens a lightbox at full width; `←` / `→` walk the cards that are currently visible, `Esc` or a backdrop click closes it. |
| `copy path` | Copies the scene path shown on the card (falls back to a hidden text area when the async clipboard API is unavailable). |

Every image is plain markup in the page, so with JavaScript disabled the gallery is
still fully readable — the controls are progressive enhancement.

`docs/screenshot.png` in the README is a full-page browser render of this page at a
1280 px viewport, dark theme, produced from the committed `docs/gallery.html`.
