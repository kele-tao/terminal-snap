"""Exact-pixel comparison of two rendered PNGs.

The whole computation runs inside Pillow's C loops (difference, per-channel max,
threshold mask, histogram, bounding box), so a 2000x2000 pair compares in a few
milliseconds. The result is deterministic: same inputs, same numbers, same highlight
image. See docs/architecture.md for the rules.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageChops, ImageStat

from .errors import UsageError

HIGHLIGHT_RGB = (255, 64, 64)
DIM_FACTOR = 0.55


@dataclass(frozen=True)
class DiffResult:
    """Outcome of comparing two PNGs over the union of their canvases."""

    a: Path
    b: Path
    width: int
    height: int
    same_size: bool
    a_size: tuple[int, int]
    b_size: tuple[int, int]
    total_pixels: int
    changed_pixels: int
    changed_ratio: float
    max_delta: int
    mean_delta: float
    bbox: tuple[int, int, int, int] | None
    tolerance: int
    threshold: float
    highlight: Path | None = None

    @property
    def passed(self) -> bool:
        """True when the share of changed pixels stays within the threshold."""
        return self.changed_ratio <= self.threshold

    def as_dict(self) -> dict[str, object]:
        """JSON-ready report; every number is the one the gate used."""
        bbox = None
        if self.bbox is not None:
            x, y, w, h = self.bbox
            bbox = {"x": x, "y": y, "w": w, "h": h}
        return {
            "a": str(self.a),
            "b": str(self.b),
            "same_size": self.same_size,
            "width": self.width,
            "height": self.height,
            "a_size": [self.a_size[0], self.a_size[1]],
            "b_size": [self.b_size[0], self.b_size[1]],
            "total_pixels": self.total_pixels,
            "changed_pixels": self.changed_pixels,
            "changed_ratio": round(self.changed_ratio, 6),
            "max_delta": self.max_delta,
            "mean_delta": round(self.mean_delta, 3),
            "bbox": bbox,
            "tolerance": self.tolerance,
            "threshold": self.threshold,
            "passed": self.passed,
            "out": str(self.highlight) if self.highlight is not None else None,
        }


def load_rgba(path: Path) -> Image.Image:
    """Open an image and normalise it to RGBA, with one-line errors for users."""
    path = Path(path)
    if not path.exists():
        raise UsageError("image not found: " + str(path))
    try:
        with Image.open(path) as handle:
            handle.load()
            return handle.convert("RGBA")
    except OSError as exc:
        raise UsageError("cannot read image " + str(path) + ": " + str(exc)) from exc


def _on_union(image: Image.Image, width: int, height: int) -> Image.Image:
    """Place an image at the top-left of a transparent canvas of the union size."""
    if image.size == (width, height):
        return image
    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    canvas.paste(image, (0, 0))
    return canvas


def _max_channel_delta(a: Image.Image, b: Image.Image) -> Image.Image:
    """Per-pixel maximum absolute channel difference as an 'L' image."""
    red, green, blue, alpha = ImageChops.difference(a, b).split()
    return ImageChops.lighter(ImageChops.lighter(red, green), ImageChops.lighter(blue, alpha))


def _changed_mask(max_delta: Image.Image, tolerance: int) -> Image.Image:
    """255 where the pixel delta exceeds the tolerance, 0 elsewhere."""
    lut = [255 if value > tolerance else 0 for value in range(256)]
    return max_delta.point(lut)


def _highlight_image(base: Image.Image, mask: Image.Image) -> Image.Image:
    """Dim the first image and paint every changed pixel in the highlight colour."""
    dimmed = base.convert("RGB").point(lambda value: round(value * DIM_FACTOR))
    painted = Image.new("RGB", base.size, HIGHLIGHT_RGB)
    return Image.composite(painted, dimmed, mask)


def _check_ranges(tolerance: int, threshold: float) -> None:
    if not 0 <= tolerance <= 255:
        raise UsageError("--tolerance must be between 0 and 255")
    if not 0.0 <= threshold <= 1.0:
        raise UsageError("--threshold must be between 0 and 1")


def diff_images(
    before: Path | str,
    after: Path | str,
    tolerance: int = 0,
    threshold: float = 0.0,
    highlight_path: Path | str | None = None,
) -> DiffResult:
    """Compare two images pixel by pixel and optionally write a highlight PNG."""
    _check_ranges(tolerance, threshold)
    a_path, b_path = Path(before), Path(after)
    a = load_rgba(a_path)
    b = load_rgba(b_path)
    same_size = a.size == b.size
    a_size, b_size = a.size, b.size
    width = max(a.size[0], b.size[0])
    height = max(a.size[1], b.size[1])
    a = _on_union(a, width, height)
    b = _on_union(b, width, height)

    max_delta = _max_channel_delta(a, b)
    mask = _changed_mask(max_delta, tolerance)
    total = width * height
    changed = mask.histogram()[255]
    box = mask.getbbox()
    bbox = (box[0], box[1], box[2] - box[0], box[3] - box[1]) if box else None

    written: Path | None = None
    if highlight_path is not None:
        written = Path(highlight_path)
        try:
            written.parent.mkdir(parents=True, exist_ok=True)
            _highlight_image(a, mask).save(written, format="PNG", optimize=True)
        except OSError as exc:
            raise UsageError("cannot write " + str(written) + ": " + str(exc)) from exc

    return DiffResult(
        a=a_path,
        b=b_path,
        width=width,
        height=height,
        same_size=same_size,
        a_size=a_size,
        b_size=b_size,
        total_pixels=total,
        changed_pixels=changed,
        changed_ratio=(changed / total) if total else 0.0,
        max_delta=int(max_delta.getextrema()[1]),
        mean_delta=float(ImageStat.Stat(max_delta).mean[0]),
        bbox=bbox,
        tolerance=tolerance,
        threshold=threshold,
        highlight=written,
    )
