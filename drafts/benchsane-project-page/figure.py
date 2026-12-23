#!/usr/bin/env python3
"""Draw the benchsane project page's figure from the recorded held-out output.

Usage: python3 drafts/benchsane-project-page/figure.py \
         path/to/benchsane/docs/calibration/holdout-49049675601.md content/projects/benchsane/figure.svg

Reads the ubuntu-latest rows of both raw-output blocks at benchsane v0.3.0. No measured value is typed by hand.
The SVG takes its colours from the site's CSS (static/css/custom.css), so it follows light and dark mode.
"""
import re
import sys

W, H = 480, 400
LEFT, RIGHT, TOP, BOTTOM = 46, 20, 14, 50
XMAX = 40


def x(v):
    return LEFT + v / XMAX * (W - LEFT - RIGHT)


def y(v):
    return H - BOTTOM - v / 100 * (H - TOP - BOTTOM)


def main(source, dest):
    text = open(source).read()
    section = text.split("## ubuntu-latest: 10 jobs")[1].split("```")[0]
    clean = section.split("Planted 5% slowdown")[0]
    slow = section.split("Planted 10% slowdown")[1]
    row = r"alert at (\d+)%: ([\d.]+)%"
    false_alarms, caught = dict(re.findall(row, clean)), dict(re.findall(row, slow))
    thresholds = [(k, float(false_alarms[k]), float(caught[k])) for k in false_alarms]

    def paired(runs, kind):
        m = re.search(rf"ubuntu-latest\s+{runs} runs\s+{kind}\s+\d+/1000 =\s+([\d.]+)%\s+CP95 \[([\d.]+), ([\d.]+)\]", text)
        return [float(v) for v in m.groups()]

    out = [
        f'<svg class="fig" viewBox="0 0 {W} {H}" role="img" aria-labelledby="fig-t" xmlns="http://www.w3.org/2000/svg">',
        '<title id="fig-t">False alarms against real 10% slowdowns caught. Thresholds from 105% to 200% trade one for the '
        'other. benchsane sits in the top left corner, with few false alarms and most slowdowns caught.</title>',
    ]
    for v in range(0, 101, 25):
        out.append(f'<line class="grid" x1="{LEFT}" x2="{W - RIGHT}" y1="{y(v):.1f}" y2="{y(v):.1f}"/>')
        out.append(f'<text class="tick" x="{LEFT - 8}" y="{y(v) + 4:.1f}" text-anchor="end">{v}%</text>')
    for v in range(0, XMAX + 1, 10):
        out.append(f'<text class="tick" x="{x(v):.1f}" y="{H - BOTTOM + 18}" text-anchor="middle">{v}%</text>')
    out.append(f'<text class="axis" x="{(LEFT + W - RIGHT) / 2:.0f}" y="{H - 8}" text-anchor="middle">False alarms when nothing changed</text>')

    path = " ".join(f"{x(fa):.1f},{y(c):.1f}" for _, fa, c in thresholds)
    out.append(f'<polyline class="thr-line" points="{path}"/>')
    offsets = {"105": (0, -12, "middle"), "110": (12, 5, "start"), "120": (12, 5, "start"), "150": (0, -12, "middle"), "200": (38, 1, "start")}
    for k, fa, c in thresholds:
        dx, dy, anchor = offsets[k]
        label = f"alert at {k}%" if k in ("105", "200") else f"{k}%"
        out.append(f'<circle class="thr" cx="{x(fa):.1f}" cy="{y(c):.1f}" r="5"><title>Alert at {k}%: {fa}% false alarms, {c}% of 10% slowdowns caught</title></circle>')
        out.append(f'<text class="lab" x="{x(fa) + dx:.1f}" y="{y(c) + dy:.1f}" text-anchor="{anchor}">{label}</text>')

    for runs in (10, 30):
        fa, fa_lo, fa_hi = paired(runs, "false alarms, no change")
        c, c_lo, c_hi = paired(runs, "planted 10% caught")
        out.append(f'<line class="ci" x1="{x(fa_lo):.1f}" x2="{x(fa_hi):.1f}" y1="{y(c):.1f}" y2="{y(c):.1f}"/>')
        out.append(f'<line class="ci" x1="{x(fa):.1f}" x2="{x(fa):.1f}" y1="{y(c_lo):.1f}" y2="{y(c_hi):.1f}"/>')
        out.append(f'<rect class="paired" x="{x(fa) - 5:.1f}" y="{y(c) - 5:.1f}" width="10" height="10"><title>benchsane, {runs} runs per side: '
                   f'{fa}% false alarms [{fa_lo}, {fa_hi}], {c}% of 10% slowdowns caught [{c_lo}, {c_hi}]</title></rect>')
        out.append(f'<text class="lab" x="{x(fa_hi) + 8:.1f}" y="{y(c) + 5:.1f}">benchsane, {runs} runs per side</text>')
    out.append("</svg>")
    open(dest, "w").write("\n".join(out) + "\n")
    print("wrote", dest, thresholds)


if __name__ == "__main__":
    main(*sys.argv[1:3])
