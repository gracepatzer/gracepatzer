#!/usr/bin/env python3
"""Build the animated banner for the profile README.

    python3 tools/build_assets.py

No dependencies beyond Python itself.

How it works
------------
* GitHub shows README images through <img>, where an SVG may animate itself
  but may not run scripts or load web fonts. The text therefore asks for the
  viewer's own system font: San Francisco on Apple devices, Segoe UI on
  Windows, and so on. It is the same font list GitHub uses for its own pages.
* The banner is written twice, light and dark. README.md picks one with
  <picture>, which follows the visitor's GitHub theme.
* The motion plays once: a pen point draws the trace and each label appears
  as the pen passes its peak. Visitors who ask their system for reduced
  motion get the finished figure with no animation.

To change the wording or colours, edit NAME, ROLE, PEAKS and THEMES below and
run this again.
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path
from xml.sax.saxutils import escape

# ── What the banner says ────────────────────────────────────────────────────
NAME = "Grace Patzer"
ROLE = "Graduate student · Forensic Science"

# The trace is the sum of these peaks: (position along a 988-unit axis,
# height, half-width, label). Labelled peaks are annotated like assignments.
PEAKS = [
    (60, 15, 9, None),
    (214, 96, 11, "Mac Apps"),
    (258, 29, 9, None),
    (368, 20, 15, None),
    (500, 66, 11, "Python Projects"),
    (543, 26, 8, None),
    (622, 16, 16, None),
    (730, 126, 10, "Computational Chemistry"),
    (772, 40, 8, None),
    (842, 22, 10, None),
    (912, 80, 11, "Academic Software"),
    (962, 18, 8, None),
]

# ── Palette: near-white grey, ink, and one accent ───────────────────────────
THEMES = {
    "light": {
        "paper": "#F5F5F7",
        "edge": "#E5E5EA",
        "ink": "#1D1D1F",
        "muted": "#6E6E73",
        "accent": "#EC8DB0",
    },
    "dark": {
        "paper": "#17181C",
        "edge": "#2C2D33",
        "ink": "#F5F5F7",
        "muted": "#98989D",
        "accent": "#F5A9C6",
    },
}

# The system font: San Francisco on Apple devices, the platform's own UI font
# elsewhere. Same list GitHub uses for its interface.
FONT = '-apple-system,BlinkMacSystemFont,"Segoe UI","Noto Sans",Helvetica,Arial,sans-serif'

START, DRAW = 0.9, 3.4  # seconds: when the pen starts, how long it draws


def n(value: float) -> str:
    """Short number for SVG attributes: 2 decimals, no trailing zeros."""
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


def peak(x: float, position: float, height: float, half_width: float) -> float:
    """A spectral line shape: part Gaussian core, part Lorentzian tails."""
    u = (x - position) / half_width
    return height * (0.6 * math.exp(-math.log(2) * u * u) + 0.4 / (1 + u * u))


def build_banner(theme: str) -> str:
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
        delay = START + DRAW * travelled[apex] / length
        # Position lives on the outer group: a CSS transform animation replaces
        # an element's own transform attribute instead of adding to it.
        labels.append(
            f'<g transform="translate({n(ax)} {n(ay)})">'
            f'<g class="lab" style="animation-delay:{n(delay)}s">'
            f'<path d="M0-9v-15" stroke="{c["ink"]}" stroke-opacity=".4" stroke-width="1.2"/>'
            f'<text y="-34" text-anchor="middle" font-size="14" font-weight="500" '
            f'letter-spacing="1.7" fill="{c["muted"]}">{escape(label.upper())}</text>'
            f"</g></g>"
        )

    ticks = [LEFT + AW * k / 10 for k in range(11)]
    end_x, end_y = points[-1]
    line = (
        f'fill="none" stroke="{c["accent"]}" stroke-width="2.6" stroke-linejoin="round"'
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" role="img" aria-labelledby="t d">
<title id="t">{escape(NAME)}</title>
<desc id="d">{escape(ROLE)}. A line spectrum whose peaks are labelled {escape(", ".join(p[3] for p in PEAKS if p[3]))}.</desc>
<style>
text{{font-family:{FONT}}}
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
<path class="fade" d="M{LEFT} {AXIS}h{AW}{"".join(f"M{n(x)} {AXIS}v7" for x in ticks)}" fill="none" stroke="{c["ink"]}" stroke-opacity=".45" stroke-width="1.2"/>
<text class="in" style="animation-delay:.15s" x="{LEFT - 3}" y="108" font-size="58" font-weight="600" letter-spacing="-1.2" fill="{c["ink"]}">{escape(NAME)}</text>
<text class="in" style="animation-delay:.4s" x="{LEFT + 1}" y="141" font-size="14.5" font-weight="600" letter-spacing="2.4" fill="{c["muted"]}">{escape(ROLE.upper())}</text>
{"".join(labels)}
<g class="live">
<path d="{trace}" {line} stroke-dasharray="{n(length + 1)}" stroke-dashoffset="{n(length + 1)}"><animate attributeName="stroke-dashoffset" from="{n(length + 1)}" to="0" begin="{START}s" dur="{DRAW}s" fill="freeze"/></path>
<g class="pen"><circle r="4.6" fill="{c["accent"]}" opacity="0"><set attributeName="opacity" to="1" begin="{START}s" fill="freeze"/><animateMotion begin="{START}s" dur="{DRAW}s" fill="freeze" path="{trace}"/></circle></g>
</g>
<g class="still"><path d="{trace}" {line}/><circle cx="{n(end_x)}" cy="{n(end_y)}" r="4.6" fill="{c["accent"]}"/></g>
</svg>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument(
        "--out",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "assets",
        help="output folder (default: assets/ next to tools/)",
    )
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    for theme in THEMES:
        svg = build_banner(theme)
        target = args.out / f"banner-{theme}.svg"
        target.write_text(svg, encoding="utf-8")
        print(f"{target.name:18} {len(svg) / 1024:5.1f} KB")


if __name__ == "__main__":
    main()
