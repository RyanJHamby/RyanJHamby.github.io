#!/usr/bin/env python3
"""Draw the benchsane project page's figure from compare_rules.log.

Usage: python3 drafts/benchsane-project-page/figure.py \
         drafts/benchsane-project-page/compare_rules.log content/projects/benchsane/figure.svg

One mark per calibration run and rule, ubuntu-latest. No measured value is typed by hand.
The SVG takes its colours from the site's CSS (static/css/custom.css), so it follows light and dark mode.
"""
import re
import sys

W, H = 480, 420
LEFT, RIGHT, TOP, BOTTOM = 46, 20, 14, 50
XMAX = 50


def x(v):
    return LEFT + v / XMAX * (W - LEFT - RIGHT)


def y(v):
    return H - BOTTOM - v / 100 * (H - TOP - BOTTOM)


def main(source, dest):
    runs = {}
    for block in re.split(r"\n(?=\d{11}\n|all\n)", open(source).read().strip()):
        run = block.strip().split("\n")[0]
        rows = re.findall(r"^ubuntu-latest\s+(stored \d+%|same job 105%|benchsane)\s+([\d.]+)%\s+([\d.]+)%", block, re.M)
        if run != "all":
            runs[run] = {rule: (float(fa), float(c)) for rule, fa, c in rows}
    assert len(runs) == 4 and all(len(r) == 7 for r in runs.values()), runs

    out = [
        f'<svg class="fig" viewBox="0 0 {W} {H}" role="img" aria-labelledby="fig-t" xmlns="http://www.w3.org/2000/svg">',
        '<title id="fig-t">False alarms against real 10% slowdowns caught, in four calibration runs. Stored-result thresholds '
        'trade one for the other. Both same-job rules sit near the left edge: the simple 105% rule catches the most, '
        'benchsane fewer.</title>',
    ]
    for v in range(0, 101, 25):
        out.append(f'<line class="grid" x1="{LEFT}" x2="{W - RIGHT}" y1="{y(v):.1f}" y2="{y(v):.1f}"/>')
        out.append(f'<text class="tick" x="{LEFT - 8}" y="{y(v) + 4:.1f}" text-anchor="end">{v}%</text>')
    for v in range(0, XMAX + 1, 10):
        out.append(f'<text class="tick" x="{x(v):.1f}" y="{H - BOTTOM + 18}" text-anchor="middle">{v}%</text>')
    out.append(f'<text class="axis" x="{(LEFT + W - RIGHT) / 2:.0f}" y="{H - 8}" text-anchor="middle">False alarms when nothing changed</text>')

    stored = [k for k in next(iter(runs.values())) if k.startswith("stored")]
    for r in runs.values():
        out.append(f'<polyline class="thr-line" points="{" ".join(f"{x(r[k][0]):.1f},{y(r[k][1]):.1f}" for k in stored)}"/>')
    for run, r in runs.items():
        for k, (fa, c) in r.items():
            px, py = x(fa), y(c)
            tip = f"<title>{k.replace('stored', 'stored result, alert at')}, run {run}: {fa}% false alarms, {c}% of 10% slowdowns caught</title>"
            if k.startswith("stored"):
                out.append(f'<circle class="thr" cx="{px:.1f}" cy="{py:.1f}" r="4.5">{tip}</circle>')
            elif k == "benchsane":
                out.append(f'<rect class="paired" x="{px - 5:.1f}" y="{py - 5:.1f}" width="10" height="10">{tip}</rect>')
            else:
                out.append(f'<path class="simple" d="M{px:.1f},{py - 6.5:.1f} l6.5,11.5 h-13 z">{tip}</path>')

    # Label each threshold beside its rightmost point, and each same-job rule beside its cluster.
    for k in stored:
        fa, c = max(r[k] for r in runs.values())
        out.append(f'<text class="lab" x="{x(fa) + 10:.1f}" y="{y(c) + 5:.1f}">{"alert at " if k.endswith("200%") else ""}{k.split()[1]}</text>')
    for k, label in (("same job 105%", "same job, over 105%"), ("benchsane", "same job, benchsane")):
        pts = [r[k] for r in runs.values()]
        out.append(f'<text class="lab" x="{x(max(p[0] for p in pts)) + 12:.1f}" y="{y(sum(p[1] for p in pts) / 4) + 5:.1f}">{label}</text>')
    out.append("</svg>")
    open(dest, "w").write("\n".join(out) + "\n")
    print("wrote", dest)


if __name__ == "__main__":
    main(*sys.argv[1:3])
