#!/usr/bin/env python3
"""Compare a stored-result threshold with two same-job rules, on benchsane's four calibration runs.

Usage: python3 -I compare_rules.py RUN=DIR [RUN=DIR ...]   (DIR = that run's extracted calibration artifacts)

Only alerts in the slower direction count, for every rule, so the columns are on the same terms. benchsane's docs
count false alarms in both directions, so its published rate is higher.
  stored N%     a job's median (30 runs, per loop iteration, startup removed) is over N% of another job's median.
                Every ordered pair of jobs is counted.
  same job 105% in one job, the median of 10 changed runs is over 105% of the median of 10 base runs.
  benchsane     in one job, exact two-sided sign test on 10 pairs, p < 0.05, slower.
Exploratory: the 105% same-job cutoff was picked after seeing the data.
"""
import glob
import json
import os
import statistics as st
import sys
from bisect import bisect_right
from math import comb

KINDS = ("aa", "0.1")
THRESHOLDS = (1.05, 1.10, 1.20, 1.50, 2.00)


def slower_by_sign_test(pairs):
    up, down = sum(b > a for a, b in pairs), sum(b < a for a, b in pairs)
    n = up + down   # ties are dropped
    p = 2 * sum(comb(n, i) for i in range(min(up, down) + 1)) / 2 ** n
    return up > down and p < 0.05


counts, runners = {}, set()
runs = [a.split("=", 1) for a in sys.argv[1:]]
for run, root in runs:
    jobs = {}
    for f in sorted(glob.glob(os.path.join(root, "**", "calibration.json"), recursive=True)):
        runner = os.path.basename(os.path.dirname(f)).rsplit("-", 1)[0]
        jobs.setdefault(runner, []).append(json.load(open(f)))
    for runner, data in jobs.items():
        runners.add(runner)
        for kind in KINDS:
            for d in data:
                for t in d["trials"][kind]:
                    base, new = zip(*t[:10])
                    for rule, hit in (("same job 105%", st.median(new) > 1.05 * st.median(base)), ("benchsane", slower_by_sign_test(t[:10]))):
                        for key in (run, "all"):
                            c = counts.setdefault((key, runner, rule, kind), [0, 0])
                            c[0] += hit
                            c[1] += 1
            def per_iteration(d, kind, side):
                s, n = d["design"]["startup_seconds"], d["design"]["iterations"]
                return sorted(st.median((p[side] - s) / n for p in t) for t in d["trials"][kind])
            stored = [per_iteration(d, "aa", 0) for d in data]
            fresh = stored if kind == "aa" else [per_iteration(d, kind, 1) for d in data]   # as in benchsane's threshold_vs_paired.py
            for thr in THRESHOLDS:
                hit = total = 0
                for i, old in enumerate(stored):
                    for j, new in enumerate(fresh):
                        if i != j:
                            hit += sum(len(new) - bisect_right(new, thr * o) for o in old)
                            total += len(old) * len(new)
                counts[run, runner, f"stored {thr:.0%}", kind] = [hit, total]

for key in [r for r, _ in runs] + ["all"]:
    print(f"\n{key}\n{'runner':18}{'rule':16}{'false alarms':>14}{'10% caught':>12}{'trials':>10}")
    for runner in sorted(runners):
        for rule in [f"stored {t:.0%}" for t in THRESHOLDS] + ["same job 105%", "benchsane"]:
            c = [counts.get((key, runner, rule, k)) for k in KINDS]
            if all(c):
                print(f"{runner:18}{rule:16}{c[0][0] / c[0][1]:>14.1%}{c[1][0] / c[1][1]:>12.1%}{c[0][1]:>10}")
