"""Gallery page: one offline HTML file with real renders and progressive enhancement."""
from __future__ import annotations

from pathlib import Path

from PIL import Image

from terminal_snap.gallery import (
    build_gallery_html,
    build_gallery_page,
    card_for,
    card_iter,
    gallery_stats,
    write_html,
)


def entry(tmp_path: Path, name: str, theme: str = "nord", rows: int = 3,
          colour: tuple[int, int, int] = (30, 34, 40)) -> dict:
    """A rendered scene on disk plus the result dict the gallery command records."""
    png = tmp_path / (name + ".png")
    Image.new("RGB", (120, 60), colour).save(png)
    scene = tmp_path / (name + ".yaml")
    scene.write_text("lines:\n  - text: hi\n", encoding="utf-8")
    return {
        "scene": str(scene),
        "out": str(png),
        "width": 120,
        "height": 60,
        "rows": rows,
        "bytes": png.stat().st_size,
        "theme": theme,
        "title": name,
    }


def test_page_is_a_single_offline_file(tmp_path: Path) -> None:
    page = build_gallery_page([entry(tmp_path, "one")])
    assert page.startswith("<!doctype html>")
    assert "http://" not in page and "https://" not in page
    assert "<script src" not in page
    assert "<link " not in page
    assert "url(" not in page


def test_page_has_the_interactive_hooks(tmp_path: Path) -> None:
    page = build_gallery_page([entry(tmp_path, "one")])
    for hook in ('id="search"', 'id="theme-toggle"', 'id="lightbox"', 'id="empty"',
                 'class="filters"', 'id="lb-prev"', 'id="lb-next"', 'id="lb-close"'):
        assert hook in page, hook


def test_script_handles_keyboard_theme_and_clipboard(tmp_path: Path) -> None:
    page = build_gallery_page([entry(tmp_path, "one")])
    for token in ("ArrowLeft", "ArrowRight", "Escape", "localStorage", "ts-theme",
                  "navigator.clipboard", "data-filter", "data-search"):
        assert token in page, token


def test_cards_embed_the_real_png_and_metadata(tmp_path: Path) -> None:
    entries = [entry(tmp_path, "alpha", theme="nord", rows=4),
               entry(tmp_path, "beta", theme="dracula", rows=9)]
    page = build_gallery_page(entries)
    assert page.count('class="card"') == 2
    assert page.count('src="data:image/png;base64,') == 2
    assert "alpha.yaml" in page and "beta.yaml" in page
    assert "120&times;60 px" in page
    assert "4 rows" in page and "9 rows" in page
    assert "Nord" in page and "Dracula" in page
    assert "alt=\"terminal screenshot: alpha.yaml\"" in page


def test_scene_paths_use_forward_slashes(tmp_path: Path) -> None:
    page = build_gallery_page([entry(tmp_path, "alpha")])
    assert "\\" not in page.split('class="card"', 1)[1].split("</figure>", 1)[0]


def test_hero_and_stats_report_the_run(tmp_path: Path) -> None:
    entries = [entry(tmp_path, "alpha", rows=4), entry(tmp_path, "beta", theme="nord", rows=6)]
    stats = gallery_stats(entries)
    assert stats["scenes"] == 2
    assert stats["themes"] == ["nord"]
    assert stats["theme_counts"] == {"nord": 2}
    assert stats["rows"] == 10
    page = build_gallery_page(entries)
    assert '<span class="num">2 scenes</span>' in page
    assert "<dd>10</dd>" in page
    assert "total png" in page


def test_single_scene_is_described_in_the_singular(tmp_path: Path) -> None:
    page = build_gallery_page([entry(tmp_path, "solo")])
    assert '<span class="num">1 scene</span>' in page
    assert "1 scenes" not in page


def test_theme_filter_chips_list_each_theme_with_a_count(tmp_path: Path) -> None:
    entries = [entry(tmp_path, "alpha", theme="nord"), entry(tmp_path, "beta", theme="nord"),
               entry(tmp_path, "gamma", theme="dracula")]
    page = build_gallery_page(entries)
    assert 'data-filter="all"' in page
    assert 'data-filter="nord"' in page and 'data-filter="dracula"' in page
    nord_chip = page.split('data-filter="nord"', 1)[1][:120]
    assert "<b>2</b>" in nord_chip
    dracula_chip = page.split('data-filter="dracula"', 1)[1][:120]
    assert "<b>1</b>" in dracula_chip


def test_theme_dot_uses_the_theme_background(tmp_path: Path) -> None:
    page = build_gallery_page([entry(tmp_path, "alpha", theme="dracula")])
    assert "background:#282a36" in page  # dracula background


def test_unknown_theme_does_not_break_the_page(tmp_path: Path) -> None:
    page = build_gallery_page([entry(tmp_path, "alpha", theme="not-a-builtin")])
    assert "not-a-builtin" in page
    assert "background:#8b949e" in page


def test_card_for_escapes_scene_names(tmp_path: Path) -> None:
    png = tmp_path / "shot.png"
    Image.new("RGB", (20, 20), (1, 2, 3)).save(png)
    markup = card_for(png, tmp_path / "a&b.yaml", "nord", 20, 20, 1)
    assert "a&amp;b.yaml" in markup
    assert "a&b.yaml" not in markup


def test_card_iter_accepts_entries_without_a_title(tmp_path: Path) -> None:
    item = entry(tmp_path, "alpha")
    item.pop("title")
    cards = card_iter([item])
    assert len(cards) == 1
    assert "alpha.yaml" in cards[0]


def test_search_index_lowercases_scene_and_theme(tmp_path: Path) -> None:
    page = build_gallery_page([entry(tmp_path, "Alpha", theme="nord")])
    card = page.split('class="card"', 1)[1].split("</figure>", 1)[0]
    assert 'data-search="' in card
    search = card.split('data-search="', 1)[1].split('"', 1)[0]
    assert "alpha.yaml" in search
    assert "nord" in search
    assert search == search.lower()


def test_page_is_deterministic(tmp_path: Path) -> None:
    entries = [entry(tmp_path, "alpha"), entry(tmp_path, "beta", theme="dracula")]
    assert build_gallery_page(entries) == build_gallery_page(entries)


def test_build_gallery_html_still_works_with_cards_only(tmp_path: Path) -> None:
    png = tmp_path / "shot.png"
    Image.new("RGB", (20, 20), (1, 2, 3)).save(png)
    card = card_for(png, tmp_path / "scene.yaml", "nord", 20, 20, 1)
    page = build_gallery_html([card])
    assert "class=\"card\"" in page
    assert "__CARDS__" not in page and "__HERO__" not in page and "__FILTERS__" not in page


def test_images_are_plain_markup_so_no_javascript_is_required(tmp_path: Path) -> None:
    page = build_gallery_page([entry(tmp_path, "alpha")])
    before_script = page.split("<script>", 1)[0]
    assert 'src="data:image/png;base64,' in before_script
    assert 'class="thumb"' in before_script


def test_write_html_creates_parent_directories(tmp_path: Path) -> None:
    target = tmp_path / "nested" / "deeper" / "page.html"
    write_html(target, "<!doctype html>")
    assert target.read_text(encoding="utf-8") == "<!doctype html>"
