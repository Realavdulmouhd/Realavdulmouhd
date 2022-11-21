# ascii portrait from assets/portrait.jpg -> assets/ascii-art.txt
# Abdulrahman Suleiman, 2022
#
# denser glyph = darker pixel. the wall gets flood-filled out from the edges
# (the shirt is boxed in by the jacket so it survives), the side light gets
# divided out with a big blur, then local contrast so eyes/brows/lips don't
# melt at 76 cols. tone range is taken from the head only, the shirt is too
# bright and would flatten the skin.
#
# only needs Pillow + NumPy, and only when the photo changes:
#   python tools/build_ascii.py


from __future__ import annotations

from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter, ImageOps

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "assets" / "portrait.jpg"

COLS = 76
CELL_ASPECT = 0.54                     # glyph width / line height on the card
CROP = (0.18, 0.0, 0.88, 0.83)         # left, top, right, bottom as fractions (whole head, a bit of air on top)
RAMP = " .:-=+*#%@"
BG_TOLERANCE = 30                      # max channel distance from the wall colour
LOCAL_CONTRAST = 0.5
FLATTEN = 1.0                          # 0..1: divide out the broad lighting gradient
FACE_ROWS = 0.7                        # top share of rows used to set the tone range
STRETCH = (4, 99)                      # percentiles over the face region
GAMMA = 1.0
SUPERSAMPLE = 6


def backdrop(rgb: np.ndarray) -> np.ndarray:
    # wall = pixels close to the corner colour that connect to the top or sides
    h, w, _ = rgb.shape
    ref = np.median(np.concatenate([rgb[:8, :8].reshape(-1, 3), rgb[:8, -8:].reshape(-1, 3)]), axis=0)
    close = np.abs(rgb.astype(int) - ref).max(axis=2) <= BG_TOLERANCE
    seen = np.zeros((h, w), dtype=bool)
    q: deque[tuple[int, int]] = deque()
    for y, x in [(0, x) for x in range(w)] + [(y, 0) for y in range(h)] + [(y, w - 1) for y in range(h)]:
        if close[y, x] and not seen[y, x]:
            seen[y, x] = True
            q.append((y, x))
    while q:
        y, x = q.popleft()
        for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
            if 0 <= ny < h and 0 <= nx < w and close[ny, nx] and not seen[ny, nx]:
                seen[ny, nx] = True
                q.append((ny, nx))
    return seen


def gaussian(a: np.ndarray, sigma: float) -> np.ndarray:
    r = int(3 * sigma)
    k = np.exp(-np.arange(-r, r + 1) ** 2 / (2 * sigma * sigma))
    k /= k.sum()
    p = np.pad(a, r, mode="reflect")
    p = np.apply_along_axis(lambda v: np.convolve(v, k, "valid"), 1, p)
    return np.apply_along_axis(lambda v: np.convolve(v, k, "valid"), 0, p)


def tone_grid() -> tuple[np.ndarray, np.ndarray]:
    # -> (tone 0..1 per cell, subject mask per cell)
    img = Image.open(SRC).convert("RGB")
    W, H = img.size
    l, t, r, b = CROP
    img = img.crop((round(l * W), round(t * H), round(r * W), round(b * H)))
    rows = round(COLS * img.height / img.width * CELL_ASPECT)

    work = img.resize((COLS * SUPERSAMPLE, rows * SUPERSAMPLE), Image.LANCZOS)
    wall = backdrop(np.asarray(work))
    subject_img = Image.fromarray((~wall * 255).astype(np.uint8)).filter(ImageFilter.MedianFilter(7))
    subject = np.asarray(subject_img) > 127

    g = np.asarray(ImageOps.grayscale(work), dtype=float)
    filled = g.copy()
    filled[~subject] = g[subject].mean()      # wall shouldn't skew the local stats
    if FLATTEN:
        light = gaussian(filled, COLS * SUPERSAMPLE / 5)
        g = g * (1 - FLATTEN) + FLATTEN * g / np.maximum(light, 1.0) * light[subject].mean()
        filled = g.copy()
        filled[~subject] = g[subject].mean()
    sigma = COLS * SUPERSAMPLE / 14
    mean = gaussian(filled, sigma)
    spread = np.sqrt(np.maximum(gaussian((filled - mean) ** 2, sigma), 1.0))
    g = g + LOCAL_CONTRAST * (filled - mean) / spread * spread.mean()

    cells = np.asarray(Image.fromarray(np.clip(g, 0, 255).astype(np.uint8)).resize((COLS, rows), Image.BOX), float)
    mask = np.asarray(subject_img.resize((COLS, rows), Image.BOX), float) / 255 > 0.5

    face = mask.copy()
    face[int(rows * FACE_ROWS):] = False
    lo, hi = np.percentile(cells[face], STRETCH)
    return np.clip((cells - lo) / (hi - lo), 0, 1) ** GAMMA, mask


def render(density: np.ndarray, mask: np.ndarray) -> list[str]:
    # space is kept for the wall only, so the hair outline never disappears
    idx = np.clip((density * (len(RAMP) - 1)).round().astype(int), 1, len(RAMP) - 1)
    return ["".join(RAMP[i] if m else " " for i, m in zip(ri, rm)).rstrip() for ri, rm in zip(idx, mask)]


def main() -> None:
    tone, mask = tone_grid()
    lines = render(1.0 - tone, mask)
    (ROOT / "assets" / "ascii-art.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"ascii: {COLS} cols x {len(lines)} rows -> assets/ascii-art.txt")


if __name__ == "__main__":
    main()
