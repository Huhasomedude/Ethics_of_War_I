"""Walsen Arms Co. identity: the single source for the mark, the engraving alphabet and the SVG files.

Pure Python (no Blender import) so the same outlines drive vector artwork and 3D stamps.
Fictional company. Run `python walsen.py` to regenerate walsen-arms/insignia and /typography.
"""
import math
import os

# ---------------------------------------------------------------- "Walsen Pantograph": single-stroke capitals
# Each glyph is a list of polylines on a grid 4 wide x 6 tall (origin bottom-left). Chamfered, never curved,
# so it can be cut with a pointed graver on a shop pantograph.
_O = [(1, 0), (3, 0), (4, 1), (4, 5), (3, 6), (1, 6), (0, 5), (0, 1), (1, 0)]
GLYPHS = {
    "A": [[(0, 0), (0, 4), (2, 6), (4, 4), (4, 0)], [(0, 2), (4, 2)]],
    "B": [[(0, 0), (0, 6), (3, 6), (4, 5), (4, 4), (3, 3), (0, 3)], [(3, 3), (4, 2), (4, 1), (3, 0), (0, 0)]],
    "C": [[(4, 5), (3, 6), (1, 6), (0, 5), (0, 1), (1, 0), (3, 0), (4, 1)]],
    "D": [[(0, 0), (0, 6), (3, 6), (4, 5), (4, 1), (3, 0), (0, 0)]],
    "E": [[(4, 6), (0, 6), (0, 0), (4, 0)], [(0, 3), (3, 3)]],
    "F": [[(4, 6), (0, 6), (0, 0)], [(0, 3), (3, 3)]],
    "G": [[(4, 5), (3, 6), (1, 6), (0, 5), (0, 1), (1, 0), (3, 0), (4, 1), (4, 3), (2, 3)]],
    "H": [[(0, 0), (0, 6)], [(4, 0), (4, 6)], [(0, 3), (4, 3)]],
    "I": [[(2, 0), (2, 6)], [(1, 0), (3, 0)], [(1, 6), (3, 6)]],
    "J": [[(4, 6), (4, 1), (3, 0), (1, 0), (0, 1)]],
    "K": [[(0, 0), (0, 6)], [(4, 6), (0, 2)], [(1.4, 3.4), (4, 0)]],
    "L": [[(0, 6), (0, 0), (4, 0)]],
    "M": [[(0, 0), (0, 6), (2, 3), (4, 6), (4, 0)]],
    "N": [[(0, 0), (0, 6), (4, 0), (4, 6)]],
    "O": [_O],
    "P": [[(0, 0), (0, 6), (3, 6), (4, 5), (4, 4), (3, 3), (0, 3)]],
    "Q": [_O, [(2.5, 1.5), (4, 0)]],
    "R": [[(0, 0), (0, 6), (3, 6), (4, 5), (4, 4), (3, 3), (0, 3)], [(2, 3), (4, 0)]],
    "S": [[(4, 5), (3, 6), (1, 6), (0, 5), (0, 4), (1, 3), (3, 3), (4, 2), (4, 1), (3, 0), (1, 0), (0, 1)]],
    "T": [[(0, 6), (4, 6)], [(2, 6), (2, 0)]],
    "U": [[(0, 6), (0, 1), (1, 0), (3, 0), (4, 1), (4, 6)]],
    "V": [[(0, 6), (2, 0), (4, 6)]],
    "W": [[(0, 6), (1, 0), (2, 3), (3, 0), (4, 6)]],
    "X": [[(0, 0), (4, 6)], [(0, 6), (4, 0)]],
    "Y": [[(0, 6), (2, 3), (4, 6)], [(2, 3), (2, 0)]],
    "Z": [[(0, 6), (4, 6), (0, 0), (4, 0)]],
    "0": [_O],
    "1": [[(1, 5), (2, 6), (2, 0)], [(1, 0), (3, 0)]],
    "2": [[(0, 5), (1, 6), (3, 6), (4, 5), (4, 4), (0, 0), (4, 0)]],
    "3": [[(0, 6), (4, 6), (2, 3.5), (3, 3.5), (4, 2.5), (4, 1), (3, 0), (1, 0), (0, 1)]],
    "4": [[(3, 0), (3, 6), (0, 2), (4, 2)]],
    "5": [[(4, 6), (0, 6), (0, 3.5), (3, 3.5), (4, 2.5), (4, 1), (3, 0), (0, 0)]],
    "6": [[(3, 6), (0, 3), (0, 1), (1, 0), (3, 0), (4, 1), (4, 2), (3, 3), (0, 3)]],
    "7": [[(0, 6), (4, 6), (1.5, 0)]],
    "8": [[(1, 3), (0, 4), (0, 5), (1, 6), (3, 6), (4, 5), (4, 4), (3, 3), (1, 3), (0, 2), (0, 1), (1, 0), (3, 0), (4, 1), (4, 2), (3, 3)]],
    "9": [[(4, 3), (1, 3), (0, 4), (0, 5), (1, 6), (3, 6), (4, 5), (4, 3), (1, 0)]],
    ".": [[(0, 0), (0, 0.6)]],
    "-": [[(0.5, 3), (3.5, 3)]],
    "/": [[(0, 0), (4, 6)]],
    "·": [[(1, 2.7), (1, 3.3)]],
    " ": [],
}
_ADVANCE = {".": 1.6, "·": 3.6, " ": 3.2}


def text_lines(text):
    """Polylines for `text` in grid units (cap height 6). Returns (lines, width)."""
    x, out = 0.0, []
    for ch in text.upper():
        out += [[(x + px, py) for px, py in line] for line in GLYPHS[ch]]
        x += _ADVANCE.get(ch, 5.6)
    return out, max(x - 1.6, 0.1)


def stroke_quads(lines, width):
    """Turn polylines into quads of the given stroke width, extended by half a width so joints close."""
    quads = []
    for line in lines:
        for (ax, ay), (bx, by) in zip(line, line[1:]):
            dx, dy = bx - ax, by - ay
            n = math.hypot(dx, dy)
            if n < 1e-9:
                continue
            tx, ty = dx / n * width * 0.45, dy / n * width * 0.45
            nx, ny = -dy / n * width / 2, dx / n * width / 2
            quads.append([(ax - tx + nx, ay - ty + ny), (ax - tx - nx, ay - ty - ny),
                          (bx + tx - nx, by + ty - ny), (bx + tx + nx, by + ty + ny)])
    return quads


# ---------------------------------------------------------------- "The Orphan" mark, in a -1..1 square
def _octagon(r):
    return [(r * math.cos(math.radians(22.5 + 45 * i)), r * math.sin(math.radians(22.5 + 45 * i))) for i in range(8)]


BUTTE = [(-0.54, -0.25), (-0.24, -0.04), (-0.11, 0.37), (-0.01, 0.50), (0.07, 0.42), (0.14, 0.45), (0.27, 0.01), (0.58, -0.25)]
HORIZON = [(-0.66, -0.43), (0.66, -0.43), (0.66, -0.32), (-0.66, -0.32)]


def mark_polygons():
    """Filled convex quads/triangles and the butte polygon. Drawn identically in SVG and 3D."""
    outer, inner = _octagon(1.0), _octagon(0.84)
    ring = [[outer[i], outer[(i + 1) % 8], inner[(i + 1) % 8], inner[i]] for i in range(8)]
    return ring + [BUTTE, HORIZON]


# ---------------------------------------------------------------- SVG output
def _poly(pts, sx, sy, k):
    return "M" + " L".join(f"{sx + x * k:.2f},{sy - y * k:.2f}" for x, y in pts) + " Z"


def _mark_path(cx, cy, k):
    return f'<path d="{" ".join(_poly(p, cx, cy, k) for p in mark_polygons())}" fill="currentColor"/>'


def _text_path(text, x, y, cap, weight=0.16, centre=False):
    lines, w = text_lines(text)
    k = cap / 6
    if centre:
        x -= w * k / 2
    d = " ".join("M" + " L".join(f"{x + px * k:.2f},{y - py * k:.2f}" for px, py in line) for line in lines)
    return (f'<path d="{d}" fill="none" stroke="currentColor" stroke-width="{cap * weight:.2f}" '
            f'stroke-linecap="square" stroke-linejoin="bevel"/>')


def _svg(w, h, body, bg="#17181a", fg="#d2a861"):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" color="{fg}">'
            f'<rect width="{w}" height="{h}" fill="{bg}"/>{body}</svg>\n')


def write_all(root):
    ins, typ = os.path.join(root, "insignia"), os.path.join(root, "typography")
    os.makedirs(ins, exist_ok=True)
    os.makedirs(typ, exist_ok=True)
    files = {
        os.path.join(ins, "walsen-mark.svg"): _svg(240, 240, _mark_path(120, 120, 100)),
        os.path.join(ins, "walsen-lockup.svg"): _svg(
            760, 240, _mark_path(120, 120, 96) + _text_path("WALSEN ARMS CO.", 250, 112, 46)
            + _text_path("WALSENBURG · COLORADO", 252, 170, 24, 0.13)),
        os.path.join(ins, "walsen-brass-plate.svg"): _svg(
            600, 200, '<rect x="8" y="8" width="584" height="184" rx="10" fill="none" stroke="currentColor" stroke-width="4"/>'
            + _mark_path(90, 100, 66) + _text_path("HUERFANO .45", 178, 86, 40)
            + _text_path("WALSEN ARMS CO.", 180, 130, 22, 0.13) + _text_path("SERIAL H45-0042", 180, 170, 18, 0.13),
            bg="#a8834a", fg="#1b140a"),
        os.path.join(typ, "walsen-pantograph.svg"): _svg(
            900, 300, _text_path("ABCDEFGHIJKLM", 450, 80, 44, 0.13, True) + _text_path("NOPQRSTUVWXYZ", 450, 165, 44, 0.13, True)
            + _text_path("0123456789 .-/ ·", 450, 250, 44, 0.13, True)),
    }
    for path, text in files.items():
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
    return list(files)


if __name__ == "__main__":
    for f in write_all(os.path.join(os.path.dirname(__file__), "..", "..", "walsen-arms")):
        print("wrote", os.path.relpath(f))
