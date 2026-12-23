+++
title = "benchsane"
description = "Benchmark regression checks for CI that compare old and new code on the same machine, with a published false-alarm rate."
weight = 1
aliases = []
[params]
tags_line = "Python · statistics · GitHub Actions"
status = "Nov 2026 – Present"
+++

**Nov 2026 - Present**

[GitHub repository](https://github.com/RyanJHamby/benchsane) · [PyPI](https://pypi.org/project/benchsane/) · [Method](https://github.com/RyanJHamby/benchsane/blob/v0.3.0/docs/METHODOLOGY.md)

benchsane tells you whether a pull request made your benchmarks slower. It runs the old and new code in the same CI job, taking turns, and flags a benchmark only when an exact statistical test says the difference is unlikely to be noise.

## The problem

A common way to catch slowdowns in CI is to store each benchmark result and alert when the next one is some percentage worse. On shared runners, the two results often come from different machines. Across ten `ubuntu-latest` jobs, the fastest got through 1.81 times as many iterations of the same loop as the slowest. An alert can fire because the machine changed, with the code untouched.

## What I measured

I ran identical code against itself, and against a copy made 10% slower on purpose, across ten jobs on each type of GitHub runner. Then I counted how often each approach raised a false alarm and how often it caught the real slowdown.

<figure class="chart">
<p class="chart-title">Every alert threshold either fired often on unchanged code or missed nearly every slowdown</p>
<p class="chart-sub">Share of real 10% slowdowns caught, by <span class="key key-b">● threshold on a stored result</span> and <span class="key key-a">■ benchsane</span>. Top left is best.</p>
{{< inline-svg "figure.svg" >}}
<figcaption>GitHub-hosted <code>ubuntu-latest</code>, 10 jobs, 1,000 trials of each kind, one CPU-bound Python loop. Blue bars are 95% intervals. Thresholds have none, because their comparisons reuse the same ten jobs. <a href="https://github.com/RyanJHamby/benchsane/blob/v0.3.0/docs/calibration/holdout-49049675601.md">Run 49049675601</a>, December 2026.</figcaption>
</figure>

The same results as a table:

| `ubuntu-latest` | False alarms | 10% slowdowns caught |
|---|---:|---:|
| Alert at 105% | 32.4% | 69.6% |
| Alert at 110% | 20.5% | 49.3% |
| Alert at 120% | 18.2% | 19.6% |
| Alert at 150% | 11.7% | 15.7% |
| Alert at 200% | 0.0% | 1.0% |
| benchsane, 10 runs | 2.4% (1.5–3.6) | 81.3% (78.7–83.7) |
| benchsane, 30 runs | 4.3% (3.1–5.7) | 99.9% (99.4–100.0) |

Brackets are 95% intervals. 200% is the default in [github-action-benchmark](https://github.com/benchmark-action/github-action-benchmark). The threshold rows come from my own script applying that rule to these measurements, not from running that tool.

GitHub's Arm runners gave a similar picture. A 110% alert fired on 26.7% of unchanged code and caught 48.7% of the slowdowns. benchsane with 10 runs had 1.5% false alarms (0.8–2.5) and caught 81.1% (78.5–83.5).

The [plan and pass bars](https://github.com/RyanJHamby/benchsane/blob/v0.3.0/journal/decisions.md) were committed before this run. One bar passed: with 10 runs, the false-alarm rate stayed under 5% on both Linux runners, including the top of its interval. The other failed. Four of the seven numbers I had already published, from an earlier run, fell outside the new intervals. Three were detection rates I had stated too low, and one was a false-alarm rate I had stated too low (1.5%, now 2.4%). The project now quotes the new run and shows the old one beside it.

## How it works

- **Same machine, taking turns.** Each round runs both versions, in an order that is randomized and then balanced, so a slow or drifting machine affects both.
- **An exact test on the pairs.** A sign test asks how often the new code lost its round. It needs no assumption about how the noise is distributed. A correction for the number of benchmarks keeps large suites from producing extra false alarms.
- **Results you can recheck.** Each run saves every raw timing and the random seed, so the verdict can be recomputed later.

The sign test is not the most sensitive choice. With 10 runs, the four alternatives I compared caught 54–63% of 5% slowdowns on `ubuntu-latest`, against 37.8% for the sign test. It stayed the default because it was the only one of the five whose false-alarm interval stayed under 5% there.

Running both versions in one job is not a new idea. [asv](https://github.com/airspeed-velocity/asv), [cbdr](https://github.com/asayers/cbdr) and [tango](https://github.com/bazhenov/tango) all do a form of it. benchsane works across languages, reads the output formats github-action-benchmark reads, needs no server or account, and publishes its error rates with the raw data.

## Limits

- **It costs CI time.** The defaults run your suite 22 to 34 times per job.
- **Ten runs miss small changes.** They caught 37.8% of 5% slowdowns on `ubuntu-latest`, and 30 runs caught 91.4%.
- **Suites are harder than single benchmarks.** At the defaults, a 10% slowdown in one benchmark of a 10-benchmark suite was caught 67.9% of the time.
- **The evidence is narrow.** The rates come from one small CPU-bound loop on ten jobs per runner type. Memory-heavy, multi-threaded and I/O-heavy code may behave differently.
- **macOS runners are too noisy** for small changes. Ten runs caught 38.1% of 10% slowdowns.
- **It is early.** The current version is 0.3.0, and the command line can still change.

## Try it

In a repository that already has benchmarks, this prints a GitHub Actions workflow for the harness it finds:

```bash
uvx benchsane@0.3.0 init-ci
```

To regenerate the numbers on this page from the raw data:

```bash
git clone --branch v0.3.0 https://github.com/RyanJHamby/benchsane && cd benchsane
bash scripts/reproduce.sh 49049675601
```

## How it was built

AI agents (Claude) wrote most of the code, analysis scripts and docs, and drafted this page, under my direction. Their changes went through pull requests that I reviewed and merged. The [engineering journal](https://github.com/RyanJHamby/benchsane/blob/v0.3.0/journal/decisions.md) records the decisions and dead ends.
