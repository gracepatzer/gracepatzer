#!/usr/bin/env python3
"""Build the animated banner for the profile README.

    python tools/build_assets.py --fonts .cache/fonts

Needs fontTools (pip install fonttools) and three open-licensed (SIL OFL)
fonts somewhere under the --fonts folder, from github.com/google/fonts:

    Newsreader.ttf            ofl/newsreader/Newsreader[opsz,wght].ttf, renamed
    IBMPlexMono-Regular.ttf   ofl/ibmplexmono/
    IBMPlexMono-Medium.ttf    ofl/ibmplexmono/

How it works
------------
* GitHub shows README images through <img>, where an SVG may animate itself
  but may not run scripts or load fonts. So the lettering is converted to
  outlines here, with the font's own kerning, and looks the same everywhere.
* The banner is written twice, light and dark. README.md picks one with
  <picture>, which follows the visitor's GitHub theme.
* The motion plays once: a pen point draws the trace and each label appears
  as the pen passes its peak. Visitors who ask their system for reduced
  motion get the finished figure with no animation.

To change the wording, edit NAME, ROLE and PEAKS below and run this again.
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

# ── What the banner says ────────────────────────────────────────────────────
NAME = "Grace Patzer"
ROLE = "MS student · forensic chemistry"

# The trace is the sum of these peaks: (position along a 988-unit axis,
# height, half-width, label). Labelled peaks are annotated like assignments.
PEAKS = [
    (60, 15, 9, None),
    (214, 96, 11, "Mac software"),
    (258, 29, 9, None),
    (368, 20, 15, None),
    (500, 66, 11, "Python projects"),
    (543, 26, 8, None),
    (622, 16, 16, None),
    (730, 126, 10, "Computational chemistry"),
    (772, 40, 8, None),
    (842, 22, 10, None),
    (912, 80, 11, "Academic aids"),
    (962, 18, 8, None),
]

# ── Palette: muted white, ink, and one accent ───────────────────────────────
THEMES = {
    "light": {
        "paper": "#F5F3EE",
        "edge": "#E2DED5",
        "ink": "#1D1C1A",
        "muted": "#6E6A62",
        "accent": "#B23A2E",
    },
    "dark": {
        "paper": "#14181E",
        "edge": "#2B323B",
        "ink": "#ECE8E0",
        "muted": "#9C988F",
        "accent": "#E8705D",
    },
}

START, DRAW = 0.9, 3.4  # seconds: when the pen starts, how long it draws


def n(value: float) -> str:
    """Short number for SVG attributes: 2 decimals, no trailing zeros."""
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


# ── Text to outlines ────────────────────────────────────────────────────────
def pair_kerning(font: TTFont):
    """kern(left, right) -> adjustment in font units, read from the font's
    GPOS 'kern' feature (pair lookups only, which is what Latin text uses)."""
    if "GPOS" not in font or not font["GPOS"].table.LookupList:
        return lambda left, right: 0
    table = font["GPOS"].table
    wanted = sorted(
        {
            index
            for record in table.FeatureList.FeatureRecord
            if record.FeatureTag == "kern"
            for index in record.Feature.LookupListIndex
        }
    )
    lookups = []
    for index in wanted:
        lookup = table.LookupList.Lookup[index]
        subtables = [
            st.ExtSubTable if lookup.LookupType == 9 else st for st in lookup.SubTable
        ]
        subtables = [st for st in subtables if type(st).__name__ == "PairPos"]
        if subtables:
            lookups.append(subtables)

    def kern(left: str, right: str) -> int:
        total = 0
        for subtables in lookups:
            # Within a lookup, the first subtable that matches the pair wins.
            for st in subtables:
                if left not in st.Coverage.glyphs:
                    continue
                if st.Format == 1:
                    pairs = st.PairSet[st.Coverage.glyphs.index(left)]
                    value = next(
                        (r.Value1 for r in pairs.PairValueRecord if r.SecondGlyph == right),
                        None,
                    )
                    if value is None:
                        continue
                else:
                    first = st.ClassDef1.classDefs.get(left, 0)
                    second = st.ClassDef2.classDefs.get(right, 0)
                    value = st.Class1Record[first].Class2Record[second].Value1
                total += getattr(value, "XAdvance", 0) or 0
                break
        return total

    return kern


class Face:
    """One font (or one instance of a variable font) that can outline text."""

    def __init__(self, path: Path, axes: dict | None = None):
        font = TTFont(str(path))
        if axes and "fvar" in font:
            font = instancer.instantiateVariableFont(font, axes)
        self.upm = font["head"].unitsPerEm
        self.cmap = font.getBestCmap()
        self.glyphs = font.getGlyphSet()
        self.metrics = font["hmtx"].metrics
        self.kern = pair_kerning(font)

    def line(self, text: str, size: float, tracking: float = 0.0):
        """A string as one SVG path with its baseline at y=0: (path, width)."""
        scale = size / self.upm
        pen, x, previous = SVGPathPen(self.glyphs, ntos=n), 0.0, None
        for ch in text:
            name = self.cmap[ord(ch)]
            if previous:
                x += self.kern(previous, name) * scale
            # Fonts are y-up, SVG is y-down: flip while scaling to pixels.
            self.glyphs[name].draw(TransformPen(pen, (scale, 0, 0, -scale, x, 0)))
            x += self.metrics[name][0] * scale + tracking
            previous = name
        return pen.getCommands(), x - tracking


# ── Banner ──────────────────────────────────────────────────────────────────
def peak(x: float, position: float, height: float, half_width: float) -> float:
    """A spectral line shape: part Gaussian core, part Lorentzian tails."""
    u = (x - position) / half_width
    return height * (0.6 * math.exp(-math.log(2) * u * u) + 0.4 / (1 + u * u))


def build_banner(theme: str, serif: Face, mono: Face, mono_medium: Face) -> str:
    c = THEMES[theme]
    W, H = 1100, 404
    LEFT, AW = 56, 988  # plot area: left edge and width
    AXIS, FLOOR = 350, 337  # y of the axis line, and of the trace's baseline

    xs = list(range(AW + 1))
    ys = [FLOOR - sum(peak(x, p, h, w) for p, h, w, _ in PEAKS) for x in xs]
    points = [(LEFT + x, y) for x, y in zip(xs, ys)]
    trace = "M" + " ".join(f"{n(x)} {n(y)}" for x, y in points)

    # Distance along the trace to each point. The pen moves at constant speed,
    # so this is what times each label to the moment the pen reaches its peak.
    travelled = [0.0]
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        travelled.append(travelled[-1] + math.hypot(x1 - x0, y1 - y0))
    length = travelled[-1]

    labels = []
    for position, _, _, label in PEAKS:
        if not label:
            continue
        near = min(range(len(xs)), key=lambda k: abs(xs[k] - position))
        apex = min(range(max(0, near - 8), min(len(xs), near + 9)), key=lambda k: ys[k])
        ax, ay = points[apex]
        d, width = mono.line(label.upper(), 15, tracking=1.6)
        delay = START + DRAW * travelled[apex] / length
        labels.append(
            f'<g transform="translate({n(ax)} {n(ay)})">'
            f'<g class="lab" style="animation-delay:{n(delay)}s">'
            f'<path d="M0-9v-15" stroke="{c["ink"]}" stroke-opacity=".45" stroke-width="1.2"/>'
            f'<path transform="translate({n(-width / 2)} -34)" d="{d}" fill="{c["muted"]}"/>'
            f"</g></g>"
        )

    name_d, _ = serif.line(NAME, 62)
    role_d, _ = mono_medium.line(ROLE.upper(), 15, tracking=2.3)
    ticks = [LEFT + AW * k / 10 for k in range(11)]
    end_x, end_y = points[-1]
    line = (
        f'fill="none" stroke="{c["accent"]}" stroke-width="2.4" stroke-linejoin="round"'
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" role="img" aria-labelledby="t d">
<title id="t">{NAME}</title>
<desc id="d">{ROLE}. A line spectrum whose peaks are labelled {", ".join(p[3] for p in PEAKS if p[3])}.</desc>
<style>
.in,.lab{{animation:in .9s cubic-bezier(.2,.7,.2,1) both}}
.fade{{animation:fade 1.1s ease-out .35s both}}
@keyframes in{{from{{opacity:0;transform:translateY(7px)}}}}
@keyframes fade{{from{{opacity:0}}}}
.pen{{animation:breathe 3.6s ease-in-out {n(START + DRAW + 0.8)}s infinite}}
@keyframes breathe{{50%{{opacity:.3}}}}
.still{{display:none}}
@media (prefers-reduced-motion:reduce){{.in,.lab,.fade,.pen{{animation:none}}.live{{display:none}}.still{{display:inline}}}}
</style>
<rect x=".75" y=".75" width="{W - 1.5}" height="{H - 1.5}" rx="10" fill="{c["paper"]}" stroke="{c["edge"]}" stroke-width="1.5"/>
<path class="fade" d="M{LEFT} {AXIS}h{AW}{"".join(f"M{n(x)} {AXIS}v7" for x in ticks)}" fill="none" stroke="{c["ink"]}" stroke-opacity=".5" stroke-width="1.2"/>
<g transform="translate(54 110)"><path class="in" style="animation-delay:.15s" d="{name_d}" fill="{c["ink"]}"/></g>
<g transform="translate(57 143)"><path class="in" style="animation-delay:.4s" d="{role_d}" fill="{c["muted"]}"/></g>
{"".join(labels)}
<g class="live">
<path d="{trace}" {line} stroke-dasharray="{n(length + 1)}" stroke-dashoffset="{n(length + 1)}"><animate attributeName="stroke-dashoffset" from="{n(length + 1)}" to="0" begin="{START}s" dur="{DRAW}s" fill="freeze"/></path>
<g class="pen"><circle r="4.4" fill="{c["accent"]}" opacity="0"><set attributeName="opacity" to="1" begin="{START}s" fill="freeze"/><animateMotion begin="{START}s" dur="{DRAW}s" fill="freeze" path="{trace}"/></circle></g>
</g>
<g class="still"><path d="{trace}" {line}/><circle cx="{n(end_x)}" cy="{n(end_y)}" r="4.4" fill="{c["accent"]}"/></g>
</svg>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--fonts", required=True, type=Path, help="folder holding the fonts")
    parser.add_argument(
        "--out",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "assets",
        help="output folder (default: assets/ next to tools/)",
    )
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    def find(filename: str) -> Path:
        matches = sorted(args.fonts.rglob(filename))
        if not matches:
            parser.error(f"{filename} not found under {args.fonts} (see the top of this file)")
        return matches[0]

    serif = Face(find("Newsreader.ttf"), {"opsz": 72, "wght": 400})
    mono = Face(find("IBMPlexMono-Regular.ttf"))
    mono_medium = Face(find("IBMPlexMono-Medium.ttf"))
    for theme in THEMES:
        svg = build_banner(theme, serif, mono, mono_medium)
        target = args.out / f"banner-{theme}.svg"
        target.write_text(svg, encoding="utf-8")
        print(f"{target.name:18} {len(svg) / 1024:5.1f} KB")


if __name__ == "__main__":
    main()
