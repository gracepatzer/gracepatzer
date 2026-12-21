#!/usr/bin/env python3
"""Build the animated SVGs used by the profile README.

    python tools/build_assets.py --font .cache/fonts/Fredoka.ttf

Needs fontTools (pip install fonttools) and the Fredoka variable font
(SIL Open Font License) from https://github.com/google/fonts/tree/main/ofl/fredoka

How it works
------------
* GitHub shows README images through <img>, where an SVG may animate itself
  with CSS keyframes and SMIL but may not run scripts or load fonts. So all
  lettering is converted to outlines here and looks the same on every device.
* Each graphic is written twice, light and dark. README.md picks one with
  <picture>, which follows the visitor's GitHub theme.
* Visitors who ask their system for reduced motion get a still version.

To change the wording, edit NAME, ROLE and PHRASES below and run this again.
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

from fontTools.pens.areaPen import AreaPen
from fontTools.pens.recordingPen import RecordingPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

# ── What the profile says ───────────────────────────────────────────────────
NAME = "Grace Patzer"
ROLE = "MS student · forensic chemistry"
PHRASES = [
    "computational chemistry + spectroscopy",
    # Typed letter by letter, so check what each phrase spells on the way:
    # "analysis" briefly reads as something else, hence "chemistry" here.
    "seized-drug chemistry",
    "building Mac apps for the lab",
    "probably waiting on a calculation",
]

# ── Palette ─────────────────────────────────────────────────────────────────
PINK, PEACH, BUTTER = "#FF9EC4", "#FFBE7D", "#FFE07A"
MINT, SKY, LAVENDER = "#86DDB0", "#84C1FF", "#B9A2FF"
PEAK_COLORS = [PINK, LAVENDER, SKY, MINT, BUTTER, PEACH]

THEMES = {
    "light": {
        "bg": ("#FFE3EF", "#EDE4FF", "#DCF1FF"),
        "ink": "#4A3B76",
        "soft": "#6F5FA3",
        "outline": "#FFFFFF",
        "outline_op": 0.95,
        "blob_op": 0.6,
        "edge": "#FFFFFF",
        "edge_op": 0.85,
        "axis_op": 0.28,
        "type_ink": "#5B4B8A",
        "waves": ("#DCCFFF", "#FFC6DC", "#BFE2FF"),
        "wave_op": 0.95,
    },
    "dark": {
        "bg": ("#2C2146", "#252A55", "#1D3552"),
        "ink": "#F6F0FF",
        "soft": "#CFC3F2",
        "outline": "#18122B",
        "outline_op": 0.55,
        "blob_op": 0.3,
        "edge": "#FFFFFF",
        "edge_op": 0.12,
        "axis_op": 0.35,
        "type_ink": "#E4DAFF",
        "waves": ("#6E5BB8", "#C2668F", "#4F86C2"),
        "wave_op": 0.8,
    },
}


def n(value: float) -> str:
    """Short number for SVG attributes: 2 decimals, no trailing zeros."""
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


def frac(t: float, total: float) -> str:
    """A time as a 0..1 fraction of the cycle, for SMIL keyTimes."""
    return f"{t / total:.5f}".rstrip("0").rstrip(".") or "0"


# ── Text to outlines ────────────────────────────────────────────────────────
class Face:
    """One weight of the variable font, able to turn text into SVG paths."""

    def __init__(self, font_path: Path, weight: int):
        variable = TTFont(str(font_path))
        self.font = instancer.instantiateVariableFont(
            variable, {"wght": weight, "wdth": 100}
        )
        self.upm = self.font["head"].unitsPerEm
        self.cmap = self.font.getBestCmap()
        self.glyphs = self.font.getGlyphSet()
        self.metrics = self.font["hmtx"].metrics

    def _draw(self, ch: str, size: float, pen: SVGPathPen, dx: float = 0.0) -> float:
        """Draw one character into `pen` at x offset `dx`; return its advance."""
        name = self.cmap[ord(ch)]
        scale = size / self.upm
        # Fonts are y-up, SVG is y-down: flip while scaling to pixels.
        self.glyphs[name].draw(TransformPen(pen, (scale, 0, 0, -scale, dx, 0)))
        return self.metrics[name][0] * scale

    def silhouette(self, ch: str, size: float) -> str:
        """A character's outline with its holes filled in (the `a` without its
        counter), used as the solid backing behind the sticker-style name."""
        recording = RecordingPen()
        self.glyphs[self.cmap[ord(ch)]].draw(recording)
        contours, current = [], []
        for step in recording.value:
            if step[0] == "moveTo" and current:
                contours.append(current)
                current = []
            current.append(step)
        if current:
            contours.append(current)

        def area(contour) -> float:
            pen = AreaPen(self.glyphs)
            for op, args in contour:
                getattr(pen, op)(*args)
            return pen.value

        areas = [area(contour) for contour in contours]
        if not areas:
            return ""
        # Holes wind the opposite way from the shape that contains them.
        outer_sign = math.copysign(1, max(areas, key=abs))
        scale = size / self.upm
        out = SVGPathPen(self.glyphs, ntos=n)
        pen = TransformPen(out, (scale, 0, 0, -scale, 0, 0))
        for contour, a in zip(contours, areas):
            if math.copysign(1, a) == outer_sign:
                for op, args in contour:
                    getattr(pen, op)(*args)
        return out.getCommands()

    def layout(self, text: str, size: float, tracking: float = 0.0):
        """Per-character outlines: ([(char, path, x, advance)], total width)."""
        out, x = [], 0.0
        for ch in text:
            pen = SVGPathPen(self.glyphs, ntos=n)
            advance = self._draw(ch, size, pen)
            out.append((ch, pen.getCommands(), x, advance))
            x += advance + tracking
        return out, x - tracking

    def line(self, text: str, size: float, tracking: float = 0.0):
        """A whole string as one path: (path, width)."""
        pen, x = SVGPathPen(self.glyphs, ntos=n), 0.0
        for ch in text:
            x += self._draw(ch, size, pen, x) + tracking
        return pen.getCommands(), x - tracking


# ── Banner ──────────────────────────────────────────────────────────────────
# (centre, height, width) of each peak along a 1080-unit axis.
PEAKS = [
    (70, 42, 15), (176, 96, 13), (214, 58, 12), (352, 34, 30), (500, 124, 14),
    (612, 52, 22), (672, 80, 11), (820, 104, 17), (935, 38, 26), (1004, 66, 11),
]
SPARKLES = [  # x, y, scale
    (112, 84, 1.3), (176, 150, 0.6), (240, 196, 0.8), (322, 60, 0.9),
    (884, 64, 1.1), (962, 44, 0.6), (1010, 180, 0.8), (1094, 100, 1.4),
]
BLOBS = [  # cx, cy, r, colour, drift x, drift y, seconds
    (150, 70, 230, PINK, 70, 40, 17),
    (1050, 90, 250, SKY, -80, 50, 21),
    (520, 430, 260, MINT, 90, -50, 19),
    (900, 400, 220, PEACH, -60, -40, 23),
    (640, 40, 200, LAVENDER, 50, 30, 15),
]
SPARK = "M0-11Q1.6-1.6 11 0Q1.6 1.6 0 11Q-1.6 1.6-11 0Q-1.6-1.6 0-11Z"
CYCLE = 12  # seconds for one scan: sweep, hold, fade


def gaussian(x: float, centre: float, height: float, width: float) -> float:
    return height * math.exp(-0.5 * ((x - centre) / width) ** 2)


def build_banner(theme: str, display: Face, text: Face) -> str:
    c = THEMES[theme]
    W, H = 1200, 420
    AX, AW, BASE = 60, 1080, 372  # spectrum axis: left edge, width, baseline

    # Name: every letter is its own shape so it can pop in and bob.
    letters, name_w = display.layout(NAME, 104, tracking=1)
    name_x, name_y = (W - name_w) / 2, 160
    glyph_defs, outline, fill = {}, [], []
    i = 0
    for ch, d, x, advance in letters:
        if not d:
            continue
        glyph_defs[f"g{ord(ch)}"] = d
        glyph_defs[f"s{ord(ch)}"] = display.silhouette(ch, 104)
        style = (
            f"transform-origin:{n(advance / 2)}px 0;"
            f"animation-delay:{n(0.15 + i * 0.07)}s,{n(1.4 + i * 0.17)}s"
        )
        # Position lives on the wrapper: a CSS transform animation replaces an
        # element's own transform attribute instead of adding to it.
        for layer, prefix in ((outline, "s"), (fill, "g")):
            layer.append(
                f'<g transform="translate({n(name_x + x)} {name_y})">'
                f'<use href="#{prefix}{ord(ch)}" class="l" style="{style}"/></g>'
            )
        i += 1

    role_d, role_w = text.line(ROLE, 32, tracking=0.6)

    # Spectrum: the trace is the sum of the peaks; each peak is also filled.
    peaks = []
    for k, (centre, height, width) in enumerate(PEAKS):
        lo, hi = centre - 3.4 * width, centre + 3.4 * width
        steps = 40
        pts = [
            (lo + (hi - lo) * s / steps) for s in range(steps + 1)
        ]
        body = " ".join(
            f"{n(AX + x)} {n(BASE - gaussian(x, centre, height, width))}" for x in pts
        )
        peaks.append(
            f'<path d="M{n(AX + lo)} {BASE}L{body} {n(AX + hi)} {BASE}Z" '
            f'fill="{PEAK_COLORS[k % len(PEAK_COLORS)]}"/>'
        )
    trace = " ".join(
        f"{n(AX + x)} {n(BASE - sum(gaussian(x, *p) for p in PEAKS))}"
        for x in range(0, AW + 1, 3)
    )
    ticks = "".join(
        f"M{n(AX + AW * k / 10)} {BASE + 5}v7" for k in range(11)
    )

    sweep = AW + 20  # how far the reveal and the scan line travel
    dur = f'dur="{CYCLE}s" repeatCount="indefinite"'
    blobs = "".join(
        f'<circle class="blob" cx="{cx}" cy="{cy}" r="{r}" fill="url(#b{k})" '
        f'style="--dx:{dx}px;--dy:{dy}px;animation-duration:{secs}s"/>'
        for k, (cx, cy, r, _, dx, dy, secs) in enumerate(BLOBS)
    )
    blob_defs = "".join(
        f'<radialGradient id="b{k}"><stop offset="0" stop-color="{colour}" '
        f'stop-opacity="{c["blob_op"]}"/><stop offset="1" stop-color="{colour}" '
        f'stop-opacity="0"/></radialGradient>'
        for k, (_, _, _, colour, _, _, _) in enumerate(BLOBS)
    )
    sparkles = "".join(
        f'<g transform="translate({x} {y}) scale({s})"><path class="spark" d="{SPARK}" '
        f'style="animation-delay:{n(k * 0.43)}s"/></g>'
        for k, (x, y, s) in enumerate(SPARKLES)
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" role="img" aria-labelledby="t d">
<title id="t">{NAME}</title>
<desc id="d">{ROLE}. A pastel banner in which a spectrum draws itself.</desc>
<style>
.l{{animation:pop .7s cubic-bezier(.34,1.56,.64,1) both,bob 3.6s ease-in-out infinite}}
@keyframes pop{{from{{opacity:0;transform:translateY(28px) scale(.4)}}to{{opacity:1;transform:none}}}}
@keyframes bob{{50%{{transform:translateY(-5px)}}}}
.role{{animation:rise .8s ease-out 1.1s both}}
@keyframes rise{{from{{opacity:0;transform:translateY(12px)}}to{{opacity:1;transform:none}}}}
.blob{{animation:drift 18s ease-in-out infinite alternate}}
@keyframes drift{{to{{transform:translate(var(--dx),var(--dy))}}}}
.spark{{fill:#fff;animation:twinkle 3.4s ease-in-out infinite}}
@keyframes twinkle{{0%,100%{{opacity:0;transform:scale(.3)}}50%{{opacity:.95;transform:scale(1) rotate(45deg)}}}}
.still{{display:none}}
@media (prefers-reduced-motion:reduce){{.l,.role,.blob,.spark{{animation:none}}.spark{{opacity:.8}}.live{{display:none}}.still{{display:inline}}}}
</style>
<defs>
<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{c["bg"][0]}"/><stop offset=".5" stop-color="{c["bg"][1]}"/><stop offset="1" stop-color="{c["bg"][2]}"/></linearGradient>
<linearGradient id="glow"><stop offset="0" stop-color="{PINK}" stop-opacity="0"/><stop offset="1" stop-color="{PINK}" stop-opacity=".5"/></linearGradient>
{blob_defs}
<clipPath id="card"><rect width="{W}" height="{H}" rx="36"/></clipPath>
<clipPath id="reveal"><rect x="{AX - 10}" y="200" width="0" height="{H - 200}"><animate attributeName="width" {dur} values="0;{sweep};{sweep};0;0" keyTimes="0;.375;.9167;.9168;1"/></rect></clipPath>
{"".join(f'<path id="{gid}" d="{d}"/>' for gid, d in glyph_defs.items())}
<g id="spec"><g opacity=".82">{"".join(peaks)}</g><path d="M{trace}" fill="none" stroke="{c["ink"]}" stroke-width="4" stroke-linejoin="round" stroke-linecap="round"/></g>
</defs>
<g clip-path="url(#card)">
<rect width="{W}" height="{H}" fill="url(#bg)"/>
{blobs}
{sparkles}
<g opacity="{c["outline_op"]}"><g fill="{c["outline"]}" stroke="{c["outline"]}" stroke-width="22" stroke-linejoin="round">{"".join(outline)}</g></g>
<g fill="{c["ink"]}">{"".join(fill)}</g>
<g transform="translate({n((W - role_w) / 2)} 218)"><path class="role" d="{role_d}" fill="{c["soft"]}"/></g>
<path d="M{AX - 10} {BASE}h{AW + 20}{ticks}" fill="none" stroke="{c["ink"]}" stroke-opacity="{c["axis_op"]}" stroke-width="3" stroke-linecap="round"/>
<g class="live">
<g clip-path="url(#reveal)"><use href="#spec"/><animate attributeName="opacity" {dur} values="1;1;0;0" keyTimes="0;.8333;.9167;1"/></g>
<g opacity="0"><animateTransform attributeName="transform" type="translate" {dur} values="0 0;{sweep} 0;{sweep} 0" keyTimes="0;.375;1"/><animate attributeName="opacity" {dur} values="0;1;1;0;0" keyTimes="0;.015;.375;.41;1"/>
<rect x="{AX - 58}" y="238" width="48" height="{BASE - 238}" fill="url(#glow)"/><rect x="{AX - 11.5}" y="234" width="3" height="{BASE - 234}" rx="1.5" fill="{c["ink"]}" opacity=".55"/><circle cx="{AX - 10}" cy="234" r="5.5" fill="{PINK}"/></g>
</g>
<use href="#spec" class="still"/>
</g>
<rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="35" fill="none" stroke="{c["edge"]}" stroke-opacity="{c["edge_op"]}" stroke-width="2"/>
</svg>
"""


# ── Typing tagline ──────────────────────────────────────────────────────────
def build_typing(theme: str, face: Face) -> str:
    c = THEMES[theme]
    W, H, SIZE, BASE = 760, 64, 32, 43
    TYPE, ERASE, HOLD, GAP = 0.07, 0.035, 2.0, 0.5  # seconds

    # First pass: schedule every keystroke so the cycle length is known.
    plans, clock = [], 0.2
    for phrase in PHRASES:
        glyphs, _ = face.layout(phrase, SIZE)
        count = len(glyphs)
        on = [clock + j * TYPE for j in range(count)]
        erase_from = on[-1] + HOLD
        off = [erase_from + (count - 1 - j) * ERASE for j in range(count)]
        plans.append((glyphs, on, off))
        clock = off[0] + GAP
    total = clock

    glyph_defs, groups = {}, []
    cursor_x, cursor_on = [(0.0, W / 2)], [(0.0, 1)]
    for glyphs, on, off in plans:
        # The line stays centred as it grows, so the group slides left a little
        # with each letter and the cursor rides the right-hand end.
        shift, uses = [(0.0, W / 2)], []
        for j, (ch, d, x, advance) in enumerate(glyphs):
            shift.append((on[j], (W - (x + advance)) / 2))
            cursor_x.append((on[j], (W + x + advance) / 2))
            if d:
                glyph_defs[ch] = d
                uses.append(
                    f'<use href="#c{ord(ch)}" x="{n(x)}" y="{BASE}" opacity="0">'
                    f'<animate attributeName="opacity" calcMode="discrete" dur="{n(total)}s" '
                    f'repeatCount="indefinite" values="0;1;0" '
                    f'keyTimes="0;{frac(on[j], total)};{frac(off[j], total)}"/></use>'
                )
        for j in reversed(range(len(glyphs))):
            x = glyphs[j][2]
            shift.append((off[j], (W - x) / 2))
            cursor_x.append((off[j], (W + x) / 2))
        typed = on[-1]  # blink while the finished line is held
        cursor_on += [(typed + 0.5, 0), (typed + 1.0, 1), (typed + 1.5, 0), (typed + HOLD, 1)]
        groups.append(
            f'<g><animateTransform attributeName="transform" type="translate" calcMode="discrete" '
            f'dur="{n(total)}s" repeatCount="indefinite" '
            f'values="{";".join(n(v) + " 0" for _, v in shift)}" '
            f'keyTimes="{";".join(frac(t, total) for t, _ in shift)}"/>{"".join(uses)}</g>'
        )

    still_d, still_w = face.line(PHRASES[0], SIZE)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" role="img" aria-labelledby="t">
<title id="t">{" · ".join(PHRASES)}</title>
<style>.still{{display:none}}@media (prefers-reduced-motion:reduce){{.live{{display:none}}.still{{display:inline}}}}</style>
<defs>{"".join(f'<path id="c{ord(ch)}" d="{d}"/>' for ch, d in glyph_defs.items())}</defs>
<g class="live" fill="{c["type_ink"]}">
{"".join(groups)}
<rect x="{W / 2}" y="{BASE - 27}" width="4" height="34" rx="2" fill="{PINK}" transform="translate(4 0)"><animate attributeName="x" calcMode="discrete" dur="{n(total)}s" repeatCount="indefinite" values="{";".join(n(v) for _, v in cursor_x)}" keyTimes="{";".join(frac(t, total) for t, _ in cursor_x)}"/><animate attributeName="opacity" calcMode="discrete" dur="{n(total)}s" repeatCount="indefinite" values="{";".join(str(v) for _, v in cursor_on)}" keyTimes="{";".join(frac(t, total) for t, _ in cursor_on)}"/></rect>
</g>
<path class="still" transform="translate({n((W - still_w) / 2)} {BASE})" d="{still_d}" fill="{c["type_ink"]}"/>
</svg>
"""


# ── Footer ──────────────────────────────────────────────────────────────────
WAVES = [  # baseline, [(amplitude, cycles per width, phase)], seconds, reverse?
    (62, [(13, 2, 0.0), (6, 5, 1.3)], 34, False),
    (80, [(12, 3, 2.1), (5, 4, 0.4)], 26, True),
    (100, [(10, 2, 4.0), (5, 6, 2.6)], 19, False),
]
BUBBLES = [  # x, start y, radius, colour, seconds, delay
    (140, 78, 7, PINK, 6.0, 0.0), (310, 70, 4, SKY, 5.0, 2.2), (470, 84, 6, MINT, 7.0, 1.0),
    (655, 72, 5, BUTTER, 5.5, 3.4), (810, 80, 8, LAVENDER, 6.5, 0.6),
    (960, 74, 4, PEACH, 5.0, 2.8), (1085, 82, 6, PINK, 7.0, 4.1),
]


def build_footer(theme: str) -> str:
    c = THEMES[theme]
    W, H = 1200, 150
    waves = []
    for k, (base, parts, secs, reverse) in enumerate(WAVES):
        # Two widths long with a whole number of cycles per width, so sliding
        # it left by exactly one width loops with no visible seam.
        pts = " ".join(
            f"{x} {n(base + sum(a * math.sin(2 * math.pi * f * x / W + p) for a, f, p in parts))}"
            for x in range(0, 2 * W + 1, 8)
        )
        direction = ";animation-direction:reverse" if reverse else ""
        waves.append(
            f'<path class="wave" d="M0 {H}L{pts} {2 * W} {H}Z" fill="{c["waves"][k]}" '
            f'fill-opacity="{c["wave_op"]}" style="animation-duration:{secs}s{direction}"/>'
        )
    bubbles = "".join(
        f'<circle class="bubble" cx="{x}" cy="{y}" r="{r}" fill="{colour}" '
        f'style="animation-duration:{secs}s;animation-delay:{delay}s"/>'
        for x, y, r, colour, secs, delay in BUBBLES
    )
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" role="presentation" aria-hidden="true">
<style>
.wave{{animation:slide 24s linear infinite}}
@keyframes slide{{to{{transform:translateX(-{W}px)}}}}
.bubble{{opacity:0;animation:rise 6s ease-in infinite}}
@keyframes rise{{0%{{opacity:0;transform:translateY(0)}}20%{{opacity:.9}}100%{{opacity:0;transform:translateY(-68px)}}}}
@media (prefers-reduced-motion:reduce){{.wave,.bubble{{animation:none}}}}
</style>
<defs><clipPath id="card"><rect y="-60" width="{W}" height="{H + 60}" rx="36"/></clipPath></defs>
<g clip-path="url(#card)">{bubbles}{"".join(waves)}</g>
</svg>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--font", required=True, type=Path, help="Fredoka variable .ttf")
    parser.add_argument(
        "--out",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "assets",
        help="output folder (default: assets/ next to tools/)",
    )
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    display, text = Face(args.font, 600), Face(args.font, 500)
    for theme in THEMES:
        files = {
            f"banner-{theme}.svg": build_banner(theme, display, text),
            f"typing-{theme}.svg": build_typing(theme, text),
            f"footer-{theme}.svg": build_footer(theme),
        }
        for name, svg in files.items():
            (args.out / name).write_text(svg, encoding="utf-8")
            print(f"{name:20} {len(svg) / 1024:6.1f} KB")


if __name__ == "__main__":
    main()
