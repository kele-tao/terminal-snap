"""Pixel diff: the CI gate for "did the rendered pixels move?"."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from PIL import Image

from terminal_snap import DiffResult, diff_images
from terminal_snap.cli import main
from terminal_snap.diff import HIGHLIGHT_RGB
from terminal_snap.errors import UsageError
from terminal_snap.renderer import render_scene
from terminal_snap.scene import scene_from_text

BASE = (20, 30, 40)


def solid(path: Path, size: tuple[int, int] = (40, 20), colour: tuple[int, ...] = BASE) -> Path:
    Image.new("RGB", size, colour).save(path)
    return path


def paint_box(path: Path, box: tuple[int, int, int, int], colour: tuple[int, int, int],
              size: tuple[int, int] = (40, 20)) -> Path:
    """Write a solid BASE image with one rectangle painted in another colour."""
    image = Image.new("RGB", size, BASE)
    for x in range(box[0], box[2]):
        for y in range(box[1], box[3]):
            image.putpixel((x, y), colour)
    image.save(path)
    return path


def test_identical_images_have_zero_difference(tmp_path: Path) -> None:
    a = solid(tmp_path / "a.png")
    b = solid(tmp_path / "b.png")
    result = diff_images(a, b)
    assert isinstance(result, DiffResult)
    assert result.changed_pixels == 0
    assert result.changed_ratio == 0.0
    assert result.max_delta == 0
    assert result.mean_delta == 0.0
    assert result.bbox is None
    assert result.passed is True


def test_one_pixel_change_is_measured_exactly(tmp_path: Path) -> None:
    a = solid(tmp_path / "a.png")
    b = paint_box(tmp_path / "b.png", (5, 5, 6, 6), (220, 30, 40))
    result = diff_images(a, b)
    assert result.total_pixels == 800
    assert result.changed_pixels == 1
    assert result.changed_ratio == pytest.approx(1 / 800)
    assert result.max_delta == 200
    assert result.mean_delta == pytest.approx(200 / 800)
    assert result.bbox == (5, 5, 1, 1)
    assert result.passed is False


def test_changed_rectangle_sets_bounding_box(tmp_path: Path) -> None:
    a = solid(tmp_path / "a.png")
    b = paint_box(tmp_path / "b.png", (10, 4, 14, 8), (200, 100, 50))
    result = diff_images(a, b)
    assert result.changed_pixels == 16
    assert result.bbox == (10, 4, 4, 4)


def test_tolerance_ignores_small_channel_deltas(tmp_path: Path) -> None:
    a = solid(tmp_path / "a.png")
    b = paint_box(tmp_path / "b.png", (5, 5, 6, 6), (23, 30, 40))  # +3 red
    assert diff_images(a, b, tolerance=5).changed_pixels == 0
    assert diff_images(a, b, tolerance=2).changed_pixels == 1
    # The reported maximum delta is the raw one, not the thresholded one.
    assert diff_images(a, b, tolerance=5).max_delta == 3


def test_tolerance_255_can_never_report_a_change(tmp_path: Path) -> None:
    a = solid(tmp_path / "a.png")
    b = solid(tmp_path / "b.png", colour=(255, 255, 255))
    result = diff_images(a, b, tolerance=255)
    assert result.changed_pixels == 0
    assert result.passed is True


def test_threshold_decides_pass_or_fail(tmp_path: Path) -> None:
    a = solid(tmp_path / "a.png")
    b = paint_box(tmp_path / "b.png", (5, 5, 6, 6), (220, 30, 40))
    assert diff_images(a, b, threshold=0.01).passed is True
    assert diff_images(a, b, threshold=0.001).passed is False


def test_threshold_one_always_passes(tmp_path: Path) -> None:
    a = solid(tmp_path / "a.png")
    b = solid(tmp_path / "b.png", colour=(255, 255, 255))
    result = diff_images(a, b, threshold=1.0)
    assert result.changed_ratio == 1.0
    assert result.passed is True


def test_different_sizes_are_compared_on_the_union_canvas(tmp_path: Path) -> None:
    a = solid(tmp_path / "a.png", size=(40, 20))
    b = solid(tmp_path / "b.png", size=(50, 20))
    result = diff_images(a, b)
    assert result.same_size is False
    assert result.a_size == (40, 20)
    assert result.b_size == (50, 20)
    assert (result.width, result.height) == (50, 20)
    assert result.total_pixels == 1000
    assert result.changed_pixels == 200  # the 10 extra columns
    assert result.changed_ratio == pytest.approx(0.2)
    assert result.bbox == (40, 0, 10, 20)
    assert result.passed is False


def test_different_sizes_differ_even_when_overlap_is_identical(tmp_path: Path) -> None:
    a = solid(tmp_path / "a.png", size=(40, 20))
    b = solid(tmp_path / "b.png", size=(40, 30))
    result = diff_images(a, b)
    assert result.changed_pixels == 400
    assert result.bbox == (0, 20, 40, 10)  # the strip that only the taller image covers
    assert result.passed is False


def test_alpha_only_difference_is_a_change(tmp_path: Path) -> None:
    a_path = tmp_path / "a.png"
    b_path = tmp_path / "b.png"
    Image.new("RGBA", (10, 10), (10, 10, 10, 255)).save(a_path)
    Image.new("RGBA", (10, 10), (10, 10, 10, 128)).save(b_path)
    result = diff_images(a_path, b_path)
    assert result.changed_pixels == 100
    assert result.max_delta == 127


def test_one_pixel_image_is_supported(tmp_path: Path) -> None:
    a = solid(tmp_path / "a.png", size=(1, 1))
    b = solid(tmp_path / "b.png", size=(1, 1), colour=(21, 30, 40))
    result = diff_images(a, b)
    assert result.total_pixels == 1
    assert result.changed_pixels == 1
    assert result.changed_ratio == 1.0


def test_missing_image_raises_usage_error(tmp_path: Path) -> None:
    a = solid(tmp_path / "a.png")
    with pytest.raises(UsageError) as info:
        diff_images(a, tmp_path / "nope.png")
    assert "image not found" in info.value.message


def test_non_image_file_raises_usage_error(tmp_path: Path) -> None:
    a = solid(tmp_path / "a.png")
    junk = tmp_path / "junk.png"
    junk.write_text("this is not a png", encoding="utf-8")
    with pytest.raises(UsageError) as info:
        diff_images(a, junk)
    assert "cannot read image" in info.value.message


def test_out_of_range_flags_are_usage_errors(tmp_path: Path) -> None:
    a = solid(tmp_path / "a.png")
    with pytest.raises(UsageError):
        diff_images(a, a, tolerance=256)
    with pytest.raises(UsageError):
        diff_images(a, a, tolerance=-1)
    with pytest.raises(UsageError):
        diff_images(a, a, threshold=1.5)
    with pytest.raises(UsageError):
        diff_images(a, a, threshold=-0.01)


def test_highlight_image_marks_changed_pixels(tmp_path: Path) -> None:
    a = solid(tmp_path / "a.png")
    b = paint_box(tmp_path / "b.png", (5, 5, 7, 7), (220, 30, 40))
    highlight = tmp_path / "diff.png"
    result = diff_images(a, b, highlight_path=highlight)
    assert result.highlight == highlight
    with Image.open(highlight) as handle:
        image = handle.convert("RGB")
        assert image.size == (40, 20)
        assert image.getpixel((5, 5)) == HIGHLIGHT_RGB
        assert image.getpixel((6, 6)) == HIGHLIGHT_RGB
        dimmed = tuple(round(channel * 0.55) for channel in BASE)
        assert image.getpixel((0, 0)) == dimmed


def test_highlight_of_size_mismatch_uses_the_union_canvas(tmp_path: Path) -> None:
    a = solid(tmp_path / "a.png", size=(40, 20))
    b = solid(tmp_path / "b.png", size=(50, 25))
    highlight = tmp_path / "nested" / "diff.png"
    diff_images(a, b, highlight_path=highlight)
    with Image.open(highlight) as handle:
        assert handle.size == (50, 25)
        assert handle.convert("RGB").getpixel((45, 22)) == HIGHLIGHT_RGB


def test_highlight_is_deterministic(tmp_path: Path) -> None:
    a = solid(tmp_path / "a.png")
    b = paint_box(tmp_path / "b.png", (1, 1, 4, 4), (200, 0, 0))
    first = tmp_path / "first.png"
    second = tmp_path / "second.png"
    diff_images(a, b, highlight_path=first)
    diff_images(a, b, highlight_path=second)
    assert first.read_bytes() == second.read_bytes()


def test_json_report_fields(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    a = solid(tmp_path / "a.png")
    b = paint_box(tmp_path / "b.png", (5, 5, 6, 6), (220, 30, 40))
    assert main(["diff", str(a), str(b), "--json"]) == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["changed_pixels"] == 1
    assert payload["total_pixels"] == 800
    assert payload["same_size"] is True
    assert payload["bbox"] == {"x": 5, "y": 5, "w": 1, "h": 1}
    assert payload["passed"] is False
    assert payload["tolerance"] == 0
    assert payload["threshold"] == 0.0
    assert payload["out"] is None


def test_cli_identical_exits_zero(tmp_path: Path,
                                  capsys: pytest.CaptureFixture[str]) -> None:
    a = solid(tmp_path / "a.png")
    assert main(["diff", str(a), str(a)]) == 0
    out = capsys.readouterr().out
    assert "identical" in out
    assert "nothing changed" in out


def test_cli_reports_change_and_fails(tmp_path: Path,
                                      capsys: pytest.CaptureFixture[str]) -> None:
    a = solid(tmp_path / "a.png")
    b = paint_box(tmp_path / "b.png", (5, 5, 6, 6), (220, 30, 40))
    assert main(["diff", str(a), str(b)]) == 1
    out = capsys.readouterr().out
    assert "changed" in out
    assert "FAIL" in out
    assert "region 1x1 at (5, 5)" in out
    assert "--out" in out  # tells the user how to see where the pixels moved


def test_cli_threshold_turns_a_failure_into_a_pass(tmp_path: Path,
                                                   capsys: pytest.CaptureFixture[str]) -> None:
    a = solid(tmp_path / "a.png")
    b = paint_box(tmp_path / "b.png", (5, 5, 6, 6), (220, 30, 40))
    assert main(["diff", str(a), str(b), "--threshold", "0.01"]) == 0
    out = capsys.readouterr().out
    assert "PASS" in out


def test_cli_writes_highlight_and_names_it(tmp_path: Path,
                                           capsys: pytest.CaptureFixture[str]) -> None:
    a = solid(tmp_path / "a.png")
    b = paint_box(tmp_path / "b.png", (5, 5, 6, 6), (220, 30, 40))
    highlight = tmp_path / "diff.png"
    assert main(["diff", str(a), str(b), "--out", str(highlight)]) == 1
    assert highlight.exists()
    assert "highlight image" in capsys.readouterr().out


def test_cli_size_mismatch_is_described(tmp_path: Path,
                                        capsys: pytest.CaptureFixture[str]) -> None:
    a = solid(tmp_path / "a.png", size=(40, 20))
    b = solid(tmp_path / "b.png", size=(50, 20))
    assert main(["diff", str(a), str(b)]) == 1
    out = capsys.readouterr().out
    assert "sizes differ" in out
    assert "40x20 vs 50x20" in out
    assert "union canvas" in out


def test_cli_missing_file_is_usage_error(tmp_path: Path,
                                         capsys: pytest.CaptureFixture[str]) -> None:
    a = solid(tmp_path / "a.png")
    assert main(["diff", str(a), str(tmp_path / "nope.png")]) == 2
    assert "image not found" in capsys.readouterr().err


def test_cli_bad_threshold_is_usage_error(tmp_path: Path,
                                          capsys: pytest.CaptureFixture[str]) -> None:
    a = solid(tmp_path / "a.png")
    assert main(["diff", str(a), str(a), "--threshold", "2"]) == 2
    assert "--threshold" in capsys.readouterr().err


def test_rendering_the_same_scene_twice_is_pixel_identical(tmp_path: Path) -> None:
    scene = scene_from_text(
        "theme: nord\nlines:\n  - cmd: pytest -q\n  - out: \"\\x1b[32m3 passed\\x1b[0m\"\n"
    )
    first = tmp_path / "one.png"
    second = tmp_path / "two.png"
    render_scene(scene, first)
    render_scene(scene, second)
    result = diff_images(first, second)
    assert result.changed_pixels == 0
    assert result.passed is True


def test_a_theme_change_moves_pixels(tmp_path: Path) -> None:
    text = "lines:\n  - cmd: pytest -q\n  - out: 3 passed\n"
    first = tmp_path / "one.png"
    second = tmp_path / "two.png"
    render_scene(scene_from_text("theme: nord\n" + text), first)
    render_scene(scene_from_text("theme: dracula\n" + text), second)
    result = diff_images(first, second)
    assert result.changed_ratio > 0.5
    assert result.passed is False
