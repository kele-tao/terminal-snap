"""Build the gallery HTML page: a single offline file that showcases every render.

Each card embeds a real rendered PNG as a base64 data URI plus the scene's own
metadata, so docs/gallery.html needs no server and makes no external request. The
page adds progressive enhancement on top of plain markup: text search, one filter
chip per theme, a light / dark switch, a lightbox with keyboard navigation and a
"copy path" button. With JavaScript disabled every image is still there.

The page carries no timestamps and no random ids, so the same gallery run always
produces byte-identical HTML. See docs/architecture.md for the rules.
"""
from __future__ import annotations

import base64
import html
from collections.abc import Iterable, Sequence
from pathlib import Path

from .errors import SnapError
from .themes import Theme, load_theme

DEFAULT_DOT = "#8b949e"

CARD = """
    <figure class="card" data-scene="{scene}" data-theme="{theme_slug}" data-search="{search}" data-meta="{meta}">
      <button class="thumb" type="button" aria-label="Open {alt}">
        <img loading="lazy" alt="{alt}" src="data:image/png;base64,{payload}">
      </button>
      <figcaption>
        <div class="card-head">
          <span class="scene" title="{scene}">{scene}</span>
          <button class="copy" type="button" data-path="{scene}" aria-label="Copy the scene path">copy path</button>
        </div>
        <div class="chips">
          <span class="chip">{width}&times;{height} px</span>
          <span class="chip">{kb} KB</span>
          <span class="chip">{rows} rows</span>
          <span class="chip"><i style="background:{dot}"></i>{theme_label}</span>
        </div>
      </figcaption>
    </figure>"""

PAGE = """<!doctype html>
<html lang="en" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="dark light">
<title>terminal-snap gallery</title>
<style>
  :root {
    color-scheme: dark;
    --bg: #0b0f17;
    --bg-glow: #162139;
    --panel: #11161f;
    --panel-2: #0d1219;
    --border: #21262d;
    --border-strong: #30363d;
    --text: #e6edf3;
    --muted: #8b949e;
    --faint: #6e7681;
    --accent: #58a6ff;
    --accent-2: #7ee787;
    --chip: #161b22;
    --shadow: 0 20px 44px -28px rgba(0, 0, 0, .95);
    --radius: 16px;
    --mono: ui-monospace, "SF Mono", "Cascadia Mono", Menlo, Consolas, monospace;
    --sans: ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
  }
  html[data-theme="light"] {
    color-scheme: light;
    --bg: #f6f8fa;
    --bg-glow: #ffffff;
    --panel: #ffffff;
    --panel-2: #f6f8fa;
    --border: #d8dee4;
    --border-strong: #afb8c1;
    --text: #1f2328;
    --muted: #59636e;
    --faint: #6e7781;
    --accent: #0969da;
    --accent-2: #1a7f37;
    --chip: #eef1f4;
    --shadow: 0 18px 38px -28px rgba(31, 35, 40, .55);
  }
  [hidden] { display: none !important; }
  * { box-sizing: border-box; }
  html, body { margin: 0; }
  body {
    background: radial-gradient(1100px 460px at 50% -180px, var(--bg-glow), transparent 70%), var(--bg);
    color: var(--text);
    font: 15px/1.6 var(--sans);
    -webkit-font-smoothing: antialiased;
  }
  body.locked { overflow: hidden; }
  code { font-family: var(--mono); color: var(--accent-2); font-size: .92em; }
  .topbar {
    position: sticky; top: 0; z-index: 20;
    display: flex; align-items: center; justify-content: space-between; gap: 16px;
    padding: 12px 32px;
    background: var(--bg);
    background: color-mix(in srgb, var(--bg) 84%, transparent);
    backdrop-filter: blur(14px);
    border-bottom: 1px solid var(--border);
  }
  .brand { display: flex; align-items: center; gap: 10px; font-family: var(--mono); font-size: 14px; }
  .logo { display: grid; place-items: center; width: 26px; height: 26px; border-radius: 8px;
          background: linear-gradient(135deg, var(--accent), var(--accent-2));
          color: #0b0f17; font-weight: 700; font-size: 12px; }
  .name { font-weight: 700; letter-spacing: -.01em; }
  .tag { padding: 2px 9px; border-radius: 999px; border: 1px solid var(--border-strong);
         color: var(--accent-2); font-size: 12px; }
  .tools { display: flex; align-items: center; gap: 10px; }
  .search { display: flex; align-items: center; gap: 8px; padding: 6px 12px; border: 1px solid var(--border);
            border-radius: 999px; background: var(--panel); color: var(--muted); }
  .search:focus-within { border-color: var(--accent); box-shadow: 0 0 0 3px rgba(88, 166, 255, .22); }
  .search input { width: 230px; border: 0; outline: 0; background: transparent; color: var(--text);
                  font: 13px var(--mono); }
  .search input::placeholder { color: var(--faint); }
  .icon-btn { width: 34px; height: 34px; border-radius: 999px; border: 1px solid var(--border);
              background: var(--panel); color: var(--text); cursor: pointer; font-size: 15px; line-height: 1; }
  .icon-btn:hover { border-color: var(--accent); color: var(--accent); }
  main { max-width: 1180px; margin: 0 auto; padding: 36px 32px 64px; }
  .hero .eyebrow { margin: 0 0 10px; font: 600 11px var(--mono); letter-spacing: .14em;
                   text-transform: uppercase; color: var(--accent); }
  .hero h1 { margin: 0 0 12px; font-size: 34px; line-height: 1.18; letter-spacing: -.03em; }
  .hero h1 .num { color: var(--accent-2); }
  .hero .lede { margin: 0; max-width: 730px; color: var(--muted); }
  .stats { display: flex; flex-wrap: wrap; gap: 10px; margin: 22px 0 0; padding: 0; }
  .stats div { display: flex; align-items: baseline; gap: 8px; padding: 8px 14px; border: 1px solid var(--border);
               border-radius: 12px; background: var(--panel); }
  .stats dt { font: 600 11px var(--mono); letter-spacing: .08em; text-transform: uppercase; color: var(--faint); }
  .stats dd { margin: 0; font: 700 16px var(--mono); color: var(--text); }
  .filters { display: flex; flex-wrap: wrap; gap: 8px; margin: 28px 0 0; padding-top: 22px;
             border-top: 1px solid var(--border); }
  .filter { display: inline-flex; align-items: center; gap: 7px; padding: 5px 12px; border-radius: 999px;
            border: 1px solid var(--border); background: var(--chip); color: var(--muted);
            font: 12px var(--mono); cursor: pointer; }
  .filter b { color: var(--faint); font-weight: 600; }
  .filter i, .chip i { width: 9px; height: 9px; border-radius: 50%; display: inline-block;
                       box-shadow: 0 0 0 1px rgba(127, 127, 127, .35); }
  .filter:hover { color: var(--text); border-color: var(--border-strong); }
  .filter[aria-pressed="true"] { color: var(--text); border-color: var(--accent);
                                 background: var(--chip);
                                 background: color-mix(in srgb, var(--accent) 16%, var(--chip)); }
  .grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 26px; margin-top: 24px;
          align-items: start; }
          border: 1px solid var(--border); border-radius: var(--radius); padding: 12px;
          box-shadow: var(--shadow); transition: transform .18s ease, border-color .18s ease; }
  .card:hover { transform: translateY(-2px); border-color: var(--border-strong); }
  .thumb { display: block; width: 100%; padding: 0; border: 0; border-radius: 10px; cursor: zoom-in;
           background: var(--panel-2); overflow: hidden; }
  .thumb img { display: block; width: 100%; height: auto; border-radius: 10px; }
  .thumb:focus-visible { outline: 2px solid var(--accent); outline-offset: 3px; }
  figcaption { padding: 14px 4px 4px; display: flex; flex-direction: column; gap: 10px; }
  .card-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
  .scene { font: 600 13px var(--mono); color: var(--accent); white-space: nowrap;
           overflow: hidden; text-overflow: ellipsis; }
  .copy { flex: none; padding: 4px 10px; border-radius: 999px; border: 1px solid var(--border);
          background: transparent; color: var(--faint); font: 11px var(--mono); cursor: pointer; }
  .copy:hover { color: var(--text); border-color: var(--accent); }
  .chips { display: flex; flex-wrap: wrap; gap: 6px; }
  .chip { display: inline-flex; align-items: center; gap: 6px; padding: 3px 9px; border-radius: 999px;
          background: var(--chip); border: 1px solid var(--border); color: var(--muted); font: 11px var(--mono); }
  .empty { margin: 34px 0 0; padding: 30px; text-align: center; color: var(--muted);
           border: 1px dashed var(--border-strong); border-radius: var(--radius);
           font-family: var(--mono); font-size: 13px; }
  footer { margin-top: 42px; padding-top: 20px; border-top: 1px solid var(--border);
           color: var(--faint); font-size: 13px; }
  .lightbox { position: fixed; inset: 0; z-index: 50; display: flex; flex-direction: column; gap: 14px;
              padding: 20px 24px 26px; background: rgba(3, 6, 12, .88); backdrop-filter: blur(6px); }
  .lightbox-bar { display: flex; align-items: center; gap: 14px; color: #e6edf3; font: 12px var(--mono); }
  .lb-scene { color: #7ee787; font-weight: 600; }
  .lb-meta { color: #9aa4af; }
  .lb-stage { flex: 1; min-height: 0; display: flex; align-items: center; justify-content: center; gap: 18px; }
  .lb-stage img { max-width: min(92vw, 1180px); max-height: 100%; border-radius: 12px;
                  box-shadow: 0 30px 80px -30px rgba(0, 0, 0, .9); }
  .lb-btn { flex: none; width: 40px; height: 40px; border-radius: 999px; border: 1px solid rgba(255, 255, 255, .18);
            background: rgba(255, 255, 255, .08); color: #f0f6fc; font-size: 20px; line-height: 1; cursor: pointer; }
  .lb-btn:hover { background: rgba(255, 255, 255, .18); }
  .lb-btn:disabled { opacity: .25; cursor: default; }
  .lb-close { margin-left: auto; font-size: 15px; }
  @media (max-width: 900px) {
    .grid { grid-template-columns: 1fr; }
    .topbar { padding: 10px 18px; }
    main { padding: 24px 18px 46px; }
    .search input { width: 150px; }
    .hero h1 { font-size: 26px; }
  }
  @media (max-width: 560px) {
    .search { display: none; }
  }
</style>
</head>
<body>
<header class="topbar">
  <div class="brand">
    <span class="logo" aria-hidden="true">&gt;_</span>
    <span class="name">terminal-snap</span><span class="tag">gallery</span>
  </div>
  <div class="tools">
    <label class="search">
      <span aria-hidden="true">&#8981;</span>
      <input id="search" type="search" placeholder="Search scenes or themes" autocomplete="off"
             aria-label="Search scenes">
    </label>
    <button id="theme-toggle" class="icon-btn" type="button" aria-label="Switch to light theme"
            title="Switch light / dark">&#9790;</button>
  </div>
</header>
<main>
  <section class="hero">
__HERO__
  </section>
  <nav class="filters" aria-label="Filter by theme">
__FILTERS__
  </nav>
  <div class="grid" id="grid">
__CARDS__
  </div>
  <p class="empty" id="empty" hidden>No scene matches that search. Clear the filter to see every render again.</p>
  <footer>
    Rendered with Pillow &middot; deterministic output &middot; no external requests.
    Regenerate this page with <code>terminal-snap gallery DIR --out OUT --html page.html</code>.
  </footer>
</main>
<div class="lightbox" id="lightbox" role="dialog" aria-modal="true" aria-label="Scene preview" hidden>
  <div class="lightbox-bar">
    <span class="lb-scene" id="lb-scene"></span>
    <span class="lb-meta" id="lb-meta"></span>
    <button class="lb-btn lb-close" id="lb-close" type="button" aria-label="Close preview">&#10005;</button>
  </div>
  <div class="lb-stage">
    <button class="lb-btn" id="lb-prev" type="button" aria-label="Previous scene">&#8249;</button>
    <img id="lb-img" alt="">
    <button class="lb-btn" id="lb-next" type="button" aria-label="Next scene">&#8250;</button>
  </div>
</div>
<script>
(function () {
  var root = document.documentElement;
  var cards = Array.prototype.slice.call(document.querySelectorAll('.card'));
  var search = document.getElementById('search');
  var empty = document.getElementById('empty');
  var chips = Array.prototype.slice.call(document.querySelectorAll('.filter'));
  var toggle = document.getElementById('theme-toggle');
  var lightbox = document.getElementById('lightbox');
  var lbImg = document.getElementById('lb-img');
  var lbScene = document.getElementById('lb-scene');
  var lbMeta = document.getElementById('lb-meta');
  var lbPrev = document.getElementById('lb-prev');
  var lbNext = document.getElementById('lb-next');
  var visible = cards.slice();
  var current = 0;
  var activeTheme = 'all';

  function applyTheme(name) {
    root.setAttribute('data-theme', name);
    toggle.textContent = name === 'dark' ? '\\u263e' : '\\u2600';
    toggle.setAttribute('aria-label', name === 'dark' ? 'Switch to light theme' : 'Switch to dark theme');
    try { window.localStorage.setItem('ts-theme', name); } catch (err) { /* storage is optional */ }
  }
  try {
    var saved = window.localStorage.getItem('ts-theme');
    if (saved === 'light' || saved === 'dark') { applyTheme(saved); }
  } catch (err) { /* storage is optional */ }
  toggle.addEventListener('click', function () {
    applyTheme(root.getAttribute('data-theme') === 'dark' ? 'light' : 'dark');
  });

  function refresh() {
    var query = (search.value || '').trim().toLowerCase();
    visible = [];
    cards.forEach(function (card) {
      var themeOk = activeTheme === 'all' || card.getAttribute('data-theme') === activeTheme;
      var textOk = !query || card.getAttribute('data-search').indexOf(query) !== -1;
      var show = themeOk && textOk;
      card.hidden = !show;
      if (show) { visible.push(card); }
    });
    empty.hidden = visible.length !== 0;
  }
  search.addEventListener('input', refresh);
  chips.forEach(function (chip) {
    chip.addEventListener('click', function () {
      activeTheme = chip.getAttribute('data-filter');
      chips.forEach(function (other) {
        other.setAttribute('aria-pressed', other === chip ? 'true' : 'false');
      });
      refresh();
    });
  });

  function showSlide() {
    var card = visible[current];
    if (!card) { return; }
    var source = card.querySelector('img');
    lbImg.src = source.getAttribute('src');
    lbImg.alt = source.getAttribute('alt');
    lbScene.textContent = card.getAttribute('data-scene');
    lbMeta.textContent = (current + 1) + ' / ' + visible.length + ' \\u00b7 ' + card.getAttribute('data-meta');
    lbPrev.disabled = visible.length < 2;
    lbNext.disabled = visible.length < 2;
  }
  function openLightbox(index) {
    current = index;
    showSlide();
    lightbox.hidden = false;
    document.body.classList.add('locked');
    document.getElementById('lb-close').focus();
  }
  function step(delta) {
    if (!visible.length) { return; }
    current = (current + delta + visible.length) % visible.length;
    showSlide();
  }
  function closeLightbox() {
    lightbox.hidden = true;
    document.body.classList.remove('locked');
  }
  cards.forEach(function (card) {
    card.querySelector('.thumb').addEventListener('click', function () {
      var index = visible.indexOf(card);
      if (index !== -1) { openLightbox(index); }
    });
  });
  document.getElementById('lb-close').addEventListener('click', closeLightbox);
  lbPrev.addEventListener('click', function () { step(-1); });
  lbNext.addEventListener('click', function () { step(1); });
  lightbox.addEventListener('click', function (event) {
    if (event.target === lightbox) { closeLightbox(); }
  });
  document.addEventListener('keydown', function (event) {
    if (lightbox.hidden) { return; }
    if (event.key === 'Escape') { closeLightbox(); }
    else if (event.key === 'ArrowLeft') { step(-1); }
    else if (event.key === 'ArrowRight') { step(1); }
  });

  function fallbackCopy(text, done) {
    var area = document.createElement('textarea');
    area.value = text;
    area.setAttribute('readonly', '');
    area.style.position = 'fixed';
    area.style.opacity = '0';
    document.body.appendChild(area);
    area.select();
    try { document.execCommand('copy'); done(); } catch (err) { /* clipboard blocked: path stays selectable */ }
    document.body.removeChild(area);
  }
  function copyText(text, done) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done, function () { fallbackCopy(text, done); });
    } else {
      fallbackCopy(text, done);
    }
  }
  Array.prototype.forEach.call(document.querySelectorAll('.copy'), function (button) {
    button.addEventListener('click', function () {
      var label = button.textContent;
      copyText(button.getAttribute('data-path'), function () {
        button.textContent = 'copied';
        window.setTimeout(function () { button.textContent = label; }, 1200);
      });
    });
  });
})();
</script>
</body></html>
"""


def _hex(rgb: tuple[int, int, int]) -> str:
    return "#%02x%02x%02x" % rgb


def _theme_for(name: str) -> Theme | None:
    """Resolve a theme name for its label and background dot; None when unknown."""
    if not name:
        return None
    try:
        return load_theme(name)
    except SnapError:
        return None


def card_for(
    png_path: Path,
    scene_path: Path,
    theme: str,
    width: int,
    height: int,
    rows: int,
    title: str | None = None,
) -> str:
    """Build one gallery card for a rendered PNG."""
    png_path = Path(png_path)
    scene_path = Path(scene_path)
    payload = base64.b64encode(png_path.read_bytes()).decode("ascii")
    theme_obj = _theme_for(theme)
    theme_label = theme_obj.label if theme_obj is not None else (title or theme or "custom")
    theme_slug = theme or "custom"
    scene_label = scene_path.as_posix()
    alt = "terminal screenshot: " + scene_path.name
    kb = round(png_path.stat().st_size / 1024)
    meta = (
        str(width) + "x" + str(height) + " px, " + str(kb) + " KB, "
        + str(rows) + " rows, " + theme_label
    )
    search = " ".join([scene_label, title or "", theme_label, theme_slug]).lower()
    return CARD.format(
        alt=html.escape(alt, quote=True),
        payload=payload,
        scene=html.escape(scene_label, quote=True),
        theme_slug=html.escape(theme_slug, quote=True),
        theme_label=html.escape(theme_label, quote=True),
        search=html.escape(search, quote=True),
        meta=html.escape(meta, quote=True),
        dot=_hex(theme_obj.background) if theme_obj is not None else DEFAULT_DOT,
        width=width,
        height=height,
        rows=rows,
        kb=kb,
    )


def gallery_stats(entries: Sequence[dict]) -> dict[str, object]:
    """Aggregate the numbers the hero and the filter chips display."""
    themes: list[str] = []
    counts: dict[str, int] = {}
    total_bytes = 0
    total_rows = 0
    for entry in entries:
        name = str(entry.get("theme", ""))
        if name not in counts:
            themes.append(name)
            counts[name] = 0
        counts[name] += 1
        total_bytes += int(entry.get("bytes", 0))
        total_rows += int(entry.get("rows", 0))
    return {
        "scenes": len(entries),
        "themes": sorted(themes),
        "theme_counts": counts,
        "total_bytes": total_bytes,
        "rows": total_rows,
    }


def _plural(count: int, word: str) -> str:
    return str(count) + " " + word + ("" if count == 1 else "s")


def _hero(stats: dict[str, object]) -> str:
    scenes = int(stats.get("scenes", 0))
    themes = stats.get("themes", [])
    rows = int(stats.get("rows", 0))
    kb = round(int(stats.get("total_bytes", 0)) / 1024)
    theme_count = len(themes) if isinstance(themes, list) else 0
    parts = [
        '    <p class="eyebrow">offline &middot; no browser &middot; one command</p>',
        '    <h1><span class="num">' + _plural(scenes, "scene") + "</span>, rendered straight from YAML.</h1>",
        '    <p class="lede">Every panel on this page is a PNG that <code>terminal-snap gallery</code>',
        "    produced from a committed scene file, with Pillow and nothing else. Search it, filter it by",
        "    theme, switch the page to light, and click any render to open it full size.</p>",
        '    <dl class="stats">',
        "      <div><dt>scenes</dt><dd>" + str(scenes) + "</dd></div>",
        "      <div><dt>themes</dt><dd>" + str(theme_count) + "</dd></div>",
        "      <div><dt>rows rendered</dt><dd>" + format(rows, ",") + "</dd></div>",
        "      <div><dt>total png</dt><dd>" + format(kb, ",") + " KB</dd></div>",
        "    </dl>",
    ]
    return "\n".join(parts)


def _filters(stats: dict[str, object]) -> str:
    scenes = int(stats.get("scenes", 0))
    themes = stats.get("themes", [])
    counts = stats.get("theme_counts", {})
    theme_list = themes if isinstance(themes, list) else []
    count_map = counts if isinstance(counts, dict) else {}
    chips = [
        '    <button class="filter" type="button" data-filter="all" aria-pressed="true">All <b>'
        + str(scenes) + "</b></button>"
    ]
    for name in theme_list:
        theme_obj = _theme_for(str(name))
        label = theme_obj.label if theme_obj is not None else str(name)
        dot = _hex(theme_obj.background) if theme_obj is not None else DEFAULT_DOT
        chips.append(
            '    <button class="filter" type="button" data-filter="'
            + html.escape(str(name), quote=True) + '" aria-pressed="false">'
            + '<i style="background:' + dot + '"></i>' + html.escape(label)
            + " <b>" + str(count_map.get(name, 0)) + "</b></button>"
        )
    return "\n".join(chips)


def build_gallery_html(cards: Sequence[str], stats: dict[str, object] | None = None) -> str:
    """Assemble the full gallery page from pre-rendered cards and optional stats."""
    if stats is None:
        stats = {"scenes": len(cards), "themes": [], "theme_counts": {}, "total_bytes": 0, "rows": 0}
    return (
        PAGE.replace("__HERO__", _hero(stats))
        .replace("__FILTERS__", _filters(stats))
        .replace("__CARDS__", "".join(cards))
    )


def write_html(path: Path, text: str) -> None:
    """Write UTF-8 HTML, creating parent directories."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def card_iter(entries: Iterable[dict]) -> list[str]:
    """Build cards from the gallery command's result dictionaries."""
    out: list[str] = []
    for entry in entries:
        out.append(card_for(
            Path(str(entry["out"])),
            Path(str(entry["scene"])),
            str(entry.get("theme", "")),
            int(entry["width"]),
            int(entry["height"]),
            int(entry.get("rows", 0)),
            entry.get("title"),
        ))
    return out


def build_gallery_page(entries: Sequence[dict]) -> str:
    """Cards plus hero plus filters: the whole page for one gallery run."""
    entries = list(entries)
    return build_gallery_html(card_iter(entries), gallery_stats(entries))
